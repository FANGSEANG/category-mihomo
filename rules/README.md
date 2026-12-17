本仓库规则是本人自用规则，考虑到兼容性，通用性，不能满足所有人的需求，如需要引用，请fork到自己仓库根据自己实际情况进行修改后再使用！

## 自动校验

在规则、校验脚本或对应工作流发生变更时，以及手动运行 Actions 时，`Validate rule sets` 会进行只读检查：

- 检查文本规则、域名/通配格式、常见 Classical 语法、IP 地址族及 CIDR、端口、重复记录。
- 检查 `tailscale-ip.txt`、`tailscale-ip.yaml`、`tailscale-ip.list` 的 CIDR 集合一致且均为公开 IPv4/IPv6 主机地址；检查 MRS 非空。
- 检查 `Custom_Direct_Classical_IP.yaml` 与 `direct.list` 中独立 IP 规则的一致性。修改后者的 IP 规则时，需要同步前者。
- 检查直连/代理域名及 IP 网段的静态重叠，以及两个 Fake-IP 域名文件的交集。重叠仅作警告，不自动删除或重排。
- Tailscale 自动更新在发布前也执行文本校验。

本地执行（Python 3 标准库即可）：

```sh
python3 -m unittest discover -s scripts -p 'test_validate_rules.py'
python3 scripts/validate_rules.py
python3 scripts/validate_rules.py --verbose  # 显示全部理论通配交集
```

校验范围是当前仓库使用的规则语法，不替代实际 Mihomo 内核测试；不推断正则/逻辑规则、GeoSite、DNS 策略优先级与 TUN 底层绕过之间的所有运行时冲突。新增不同格式的 `.list` 文件时，需要按格式扩展校验脚本。旧规则文件也参与文本检查，暂不自动删除。

## 下载及加密 DNS（可选）

- Steam 中国区：已有 MetaCubeX 的 `steam@cn` Provider，推荐在主 YAML 的下载规则中显式设为 DIRECT。
- 游戏更新下载：按需引用 MetaCubeX 的 [category-game-platforms-download.mrs](https://github.com/MetaCubeX/meta-rules-dat/blob/meta/geo/geosite/category-game-platforms-download.mrs)，不必维护全量域名。建议仅针对下载分类直连，不将所有游戏平台的登录、商店和联机服务强制直连。现有 `Steam_CDN.list` 包含更广的 Steam 网络地址，按需使用。
- 加密 DNS：参考 [Aethersailor 的 Encrypted_DNS](https://github.com/Aethersailor/Custom_OpenClash_Rules/blob/main/rule/Encrypted_DNS.list) 和 [Block_Encrypted_DNS](https://github.com/Aethersailor/Custom_OpenClash_Rules/blob/main/overwrite/Block_Encrypted_DNS.conf)。不默认启用；如需阻止终端自带 DoH/DoT/DoQ，先针对指定客户端验证，避免影响路由器自身 DoH、Android 严格私人 DNS 及其他必要服务。配置了底层地址绕过的连接可能不进入 Mihomo。
