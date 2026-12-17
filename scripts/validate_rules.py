#!/usr/bin/env python3
"""Read-only checks for this repository's text rules (not a Mihomo parser)."""
from dataclasses import dataclass
from fnmatch import fnmatchcase
from ipaddress import ip_network
from pathlib import Path
import argparse
import re
import sys


ROOT = Path(__file__).resolve().parents[1]
DOMAIN_FILES = {"fakeip-filter.list", "fakeipfilter-cn.list", "fakeipfilter-!cn.list"}
REQUIRED = DOMAIN_FILES | {
    "direct.list", "proxy.list", "NAT_Pass.list", "Apple_APNs.list",
    "tailscale-ip.list", "tailscale-ip.txt", "tailscale-ip.yaml",
    "Custom_Direct_Classical_IP.yaml",
}


@dataclass(frozen=True)
class Entry:
    path: str
    line: int
    value: str
    key: tuple

    @property
    def origin(self):
        return f"{self.path}:{self.line}"


def domain(value, wild=False):
    value = value.lower()
    if wild and value.startswith("+."):
        labels = value[2:].split(".")
    else:
        labels = value.split(".")
    # Underscores are valid in DNS service labels; wildcard labels are
    # accepted only in a domain-type provider.
    pattern = r"[a-z0-9_*-]+" if wild else r"[a-z0-9_-]+"
    if len(value) > 253 or any(
        not re.fullmatch(pattern, label) or len(label) > 63
        or label.startswith("-") or label.endswith("-") for label in labels
    ):
        raise ValueError(f"invalid domain/pattern: {value}")
    return value


def split_logic(body):
    """Split parenthesized logical children without splitting their commas."""
    if not (body.startswith("(") and body.endswith(")")):
        raise ValueError("logical rule requires an outer pair of parentheses")
    body = body[1:-1]
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(body):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                raise ValueError("unbalanced parentheses")
        elif ch == "," and depth == 0:
            parts.append(body[start:i])
            start = i + 1
    if depth:
        raise ValueError("unbalanced parentheses")
    parts.append(body[start:])
    if any(not (p.strip().startswith("(") and p.strip().endswith(")")) for p in parts):
        raise ValueError("logical children must each be parenthesized")
    return [p.strip()[1:-1] for p in parts]


def classical(value):
    kind, sep, tail = value.partition(",")
    if not sep or not tail.strip():
        raise ValueError("expected TYPE,value")
    kind = kind.strip().upper()
    tail = tail.strip()
    if kind in {"AND", "OR", "NOT"}:
        children = tuple(classical(part) for part in split_logic(tail))
        if (kind == "NOT" and len(children) != 1) or (
            kind in {"AND", "OR"} and len(children) < 2
        ):
            raise ValueError(f"invalid {kind} arity")
        return (kind, children)
    if kind == "DOMAIN-REGEX":
        # Python provides a basic regex sanity check, not Go/RE2 equivalence.
        re.compile(tail)
        return (kind, tail)
    parts = [p.strip() for p in tail.split(",")]
    if kind in {"IP-CIDR", "IP-CIDR6", "SRC-IP-CIDR"}:
        if len(parts) > 2 or (len(parts) == 2 and parts[1] != "no-resolve"):
            raise ValueError("unrecognized CIDR modifier")
        if "/" not in parts[0]:
            raise ValueError("CIDR prefix is required")
        network = ip_network(parts[0], strict=True)
        if (kind == "IP-CIDR" and network.version != 4) or (
            kind == "IP-CIDR6" and network.version != 6
        ):
            raise ValueError("CIDR address family does not match rule type")
        return (kind, str(network), *parts[1:])
    if len(parts) != 1 or not parts[0]:
        raise ValueError("unexpected modifier or empty value")
    val = parts[0]
    if kind in {"DOMAIN", "DOMAIN-SUFFIX"}:
        val = domain(val)
    elif kind in {"DST-PORT", "SRC-PORT"}:
        for segment in val.split("/"):
            if not re.fullmatch(r"\d+(?:-\d+)?", segment):
                raise ValueError(f"invalid port/range: {segment}")
            endpoints = [int(p) for p in segment.split("-")]
            if not 0 <= endpoints[0] <= endpoints[-1] <= 65535:
                raise ValueError(f"invalid port/range: {segment}")
    elif kind == "NETWORK":
        val = val.upper()
        if val not in {"TCP", "UDP"}:
            raise ValueError("NETWORK must be TCP or UDP")
    elif kind == "DOMAIN-KEYWORD":
        val = val.lower()
    elif kind not in {"PROCESS-NAME", "PROCESS-PATH", "GEOIP", "GEOSITE", "IP-ASN"}:
        raise ValueError(f"unsupported rule type {kind}; extend validator for new syntax")
    return (kind, val)


def active_lines(path):
    for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        value = line.strip()
        if value and not value.startswith("#"):
            yield n, value


def read_entries(path, parser, errors, yaml_payload=False):
    result, seen = [], {}
    payload = not yaml_payload
    for n, value in active_lines(path):
        if yaml_payload and value == "payload:" and not payload:
            payload = True
            continue
        if yaml_payload:
            if not payload or not value.startswith("- "):
                errors.append(f"{path.name}:{n}: expected payload list item")
                continue
            value = value[2:].strip()
        try:
            key = parser(value)
        except (ValueError, re.error) as exc:
            errors.append(f"{path.name}:{n}: {exc}")
            continue
        entry = Entry(path.name, n, value, key)
        if key in seen:
            errors.append(f"{entry.origin}: duplicate of {seen[key].origin}: {value}")
        else:
            seen[key] = entry
        result.append(entry)
    if not result:
        errors.append(f"{path.name}: empty rule set")
    return result


def pattern_overlap(a, b):
    """Conservative DNS-label intersection: +. = zero or more prefix labels,
    * matches within one label. Return one witness, or None if not established.
    Embedded wildcard-vs-wildcard intersections may be missed.
    """
    dynamic_a, dynamic_b = a.startswith("+."), b.startswith("+.")
    x = (a[2:] if dynamic_a else a).split(".")
    y = (b[2:] if dynamic_b else b).split(".")
    if len(x) < len(y):
        if not dynamic_a:
            return None
        x = ["*"] * (len(y) - len(x)) + x
    elif len(y) < len(x):
        if not dynamic_b:
            return None
        y = ["*"] * (len(x) - len(y)) + y
    witness = []
    for left, right in zip(x, y):
        if left == right or left == "*" or right == "*":
            choice = right if left == "*" else left
            witness.append(choice.replace("*", "example"))
        elif "*" not in left and fnmatchcase(left, right):
            witness.append(left)
        elif "*" not in right and fnmatchcase(right, left):
            witness.append(right)
        else:
            return None
    return ".".join(witness)


def route_domain(entry):
    if entry.key[0] == "DOMAIN":
        return entry.key[1]
    if entry.key[0] == "DOMAIN-SUFFIX":
        return "+." + entry.key[1]
    return None


def cross_route_conflicts(direct, proxy):
    for left in direct:
        for right in proxy:
            a, b = route_domain(left), route_domain(right)
            if a and b:
                overlap = pattern_overlap(a, b)
            elif left.key[0] in {"IP-CIDR", "IP-CIDR6"} and right.key[0] in {"IP-CIDR", "IP-CIDR6"}:
                x, y = ip_network(left.key[1]), ip_network(right.key[1])
                overlap = str(x if x.prefixlen >= y.prefixlen else y) if (
                    x.version == y.version and x.overlaps(y)
                ) else None
            else:
                overlap = None
            if overlap:
                yield f"{left.origin} <> {right.origin}: {left.value} / {right.value} (overlap: {overlap})"


def cidr_only(value):
    if "/" not in value:
        raise ValueError("CIDR prefix is required")
    return ("CIDR", str(ip_network(value, strict=True)))


def validate(root, verbose=False):
    rules = root / "rules"
    errors, warnings, entries = [], [], {}
    for name in sorted(REQUIRED):
        if not (rules / name).is_file():
            errors.append(f"missing rules/{name}")
    for path in sorted(rules.glob("*.list")):
        parser = (lambda v: ("PATTERN", domain(v, wild=True))) if path.name in DOMAIN_FILES else classical
        entries[path.name] = read_entries(path, parser, errors)
    for name, parser, is_yaml in (
        ("tailscale-ip.txt", cidr_only, False),
        ("tailscale-ip.yaml", cidr_only, True),
        ("Custom_Direct_Classical_IP.yaml", classical, True),
    ):
        path = rules / name
        if path.is_file():
            entries[name] = read_entries(path, parser, errors, yaml_payload=is_yaml)
    for name, records in entries.items():
        print(f"{name}: {len(records)} active entries")
    ts_names = ("tailscale-ip.txt", "tailscale-ip.yaml", "tailscale-ip.list")
    if all(n in entries for n in ts_names):
        expected = {e.key[1] for e in entries[ts_names[0]]}
        for e in entries[ts_names[2]]:
            if e.key[0] not in {"IP-CIDR", "IP-CIDR6"} or e.key[2:] != ("no-resolve",):
                errors.append(f"{e.origin}: expected IP-CIDR/IP-CIDR6 with no-resolve")
        for name in ts_names[1:]:
            actual = {e.key[1] for e in entries[name] if len(e.key) >= 2 and isinstance(e.key[1], str)}
            if actual != expected:
                errors.append(f"{name}: CIDRs differ from tailscale-ip.txt (missing {len(expected-actual)}, extra {len(actual-expected)})")
        nets = [ip_network(s) for s in expected]
        if len(nets) < 10 or {n.version for n in nets} != {4, 6} or any(
            n.prefixlen != n.max_prefixlen or not n.network_address.is_global for n in nets
        ):
            errors.append("tailscale-ip.txt: expected public single-host IPv4 and IPv6 entries")
    if "direct.list" in entries and "Custom_Direct_Classical_IP.yaml" in entries:
        expected = {e.key for e in entries["direct.list"] if e.key[0] in {"IP-CIDR", "IP-CIDR6"}}
        actual = {e.key for e in entries["Custom_Direct_Classical_IP.yaml"]}
        if expected != actual:
            errors.append("Custom_Direct_Classical_IP.yaml differs from the standalone IP rules in direct.list")
    warnings.extend(cross_route_conflicts(
        entries.get("direct.list", []) + entries.get("NAT_Pass.list", []),
        entries.get("proxy.list", []),
    ))
    broad_overlaps = []
    for left in entries.get("fakeipfilter-cn.list", []):
        for right in entries.get("fakeipfilter-!cn.list", []):
            a, b = left.key[1], right.key[1]
            witness = pattern_overlap(a, b)
            if witness:
                detail = f"{left.origin} <> {right.origin}: {left.value} / {right.value} (example: {witness})"
                # A literal hostname or intersecting literal suffixes are
                # actionable. Wildcard-only intersections may describe names
                # that do not exist; group them to avoid drowning out NTP etc.
                exact_a = "*" not in a and not a.startswith("+.")
                exact_b = "*" not in b and not b.startswith("+.")
                if exact_a or exact_b or ("*" not in a and "*" not in b) or a == b:
                    warnings.append(detail)
                else:
                    broad_overlaps.append(detail)
    for warning in warnings:
        print(f"WARNING (review, not a failure): {warning}")
    if broad_overlaps:
        print(f"NOTE: {len(broad_overlaps)} additional theoretical wildcard intersections; use --verbose to list them.")
        if verbose:
            for detail in broad_overlaps:
                print(f"  {detail}")
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    print(f"Validation: {len(errors)} error(s), {len(warnings)} concrete overlap warning(s), {len(broad_overlaps)} theoretical wildcard intersections")
    return not errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verbose", action="store_true", help="show theoretical wildcard overlaps")
    args = parser.parse_args()
    sys.exit(0 if validate(ROOT, args.verbose) else 1)
