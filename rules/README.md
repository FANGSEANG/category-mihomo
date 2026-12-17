本仓库规则是本人自用规则，考虑到兼容性，通用性，不能满足所有人的需求，如需要引用，请fork到自己仓库根据自己实际情况进行修改后再使用！

## 规则文件

| 文件 | 用途 | 格式 |
| --- | --- | --- |
| `direct.list` | 自定义强制直连 | Classical / text |
| `proxy.list` | 自定义强制代理 | Classical / text |
| `NAT_Pass.list` | NAT 穿透、Tailscale、ZeroTier、Cloudflare Tunnel 等 | Classical / text |
| `Apple_APNs.list` | Apple 推送服务专用分流 | Classical / text |
| `fakeipfilter-cn.list` | 国内及适合国内 DNS 解析的 Fake-IP 例外 | Domain / text |
| `fakeipfilter-!cn.list` | 境外 DNS 解析的 Fake-IP 例外 | Domain / text |
| `tailscale-ip.mrs` | Tailscale 默认 STUN IP（主 YAML 及 TUN 底层绕过使用） | IP-CIDR / MRS |
| `tailscale-ip.txt`、`tailscale-ip.yaml`、`tailscale-ip.list` | 同源自动生成的文本、YAML、Classical 兼容版本 | IP-CIDR / text、YAML；Classical / text |

不再保留重复的旧 NAT、STUN 端口、单一 Fake-IP 过滤表、直连 IP 子集及 Steam CDN 副本。旧配置若仍引用这些文件，请更新至当前规则集。

## 自动校验

在规则、校验脚本或对应工作流发生变更时，以及手动运行 Actions 时，`Validate rule sets` 会进行只读检查：

- 检查文本规则、域名/通配格式、常见 Classical 语法、IP 地址族及 CIDR、端口、重复记录。
- 检查 `tailscale-ip.txt`、`tailscale-ip.yaml`、`tailscale-ip.list` 的 CIDR 集合一致且均为公开 IPv4/IPv6 主机地址；检查 MRS 非空。
- 检查直连/代理域名及 IP 网段的静态重叠，以及两个 Fake-IP 域名文件的交集。重叠仅作警告，不自动删除或重排。
- Tailscale 自动更新在发布前也执行文本校验。

本地执行（Python 3 标准库即可）：

```sh
python3 -m unittest discover -s scripts -p 'test_validate_rules.py'
python3 scripts/validate_rules.py
python3 scripts/validate_rules.py --verbose  # 显示全部理论通配交集
```

校验范围是当前仓库使用的规则语法，不替代实际 Mihomo 内核测试；不推断正则/逻辑规则、GeoSite、DNS 策略优先级与 TUN 底层绕过之间的所有运行时冲突。新增不同格式的 `.list` 文件时，需要按格式扩展校验脚本。

## 下载及加密 DNS（可选）

- Steam 中国区：已有 MetaCubeX 的 `steam@cn` Provider，推荐在主 YAML 的下载规则中显式设为 DIRECT。
- 游戏更新下载：按需引用 MetaCubeX 的 [category-game-platforms-download.mrs](https://github.com/MetaCubeX/meta-rules-dat/blob/meta/geo/geosite/category-game-platforms-download.mrs)，不必维护全量域名。建议仅针对下载分类直连，不将所有游戏平台的登录、商店和联机服务强制直连。若确有需要，可参考 Aethersailor 的 [Steam_CDN.list](https://github.com/Aethersailor/Custom_OpenClash_Rules/blob/main/rule/Steam_CDN.list)，无需在本仓库重复维护副本。
- 加密 DNS：参考 [Aethersailor 的 Encrypted_DNS](https://github.com/Aethersailor/Custom_OpenClash_Rules/blob/main/rule/Encrypted_DNS.list) 和 [Block_Encrypted_DNS](https://github.com/Aethersailor/Custom_OpenClash_Rules/blob/main/overwrite/Block_Encrypted_DNS.conf)。不默认启用；如需阻止终端自带 DoH/DoT/DoQ，先针对指定客户端验证，避免影响路由器自身 DoH、Android 严格私人 DNS 及其他必要服务。配置了底层地址绕过的连接可能不进入 Mihomo。
