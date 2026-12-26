# SR7420 Plus

面向中兴 SR7420 的 ImmortalWrt 社区开发项目。当前为 **0.2 开发测试版**，提供 USB44 安装校验修复候选和只读 LuCI 体检页。尚未实机验收，不提供可直接刷入的镜像。与中兴及上游作者无官方隶属关系。

## 为什么原版会在写盘前退出

已用 [USB44 Plan 3 完整发行](https://github.com/liuchuhan1/sr7420-immortalwrt/releases/tag/usb44-plan3-full-20261218) 对应的离线包复核 [上游 Issue #2](https://github.com/liuchuhan1/sr7420-immortalwrt/issues/2)。两个归档及启动脚本均与 GitHub 发行摘要匹配。发行脚本第 106 行排除所有符号链接，但打包清单记录的是链接目标内容的 SHA-256。这和仓库同标签中的脚本模板有差异。

| 清单 | 匹配条目 | 符号链接 | 第一处 |
|---|---:|---:|---|
| bundle.sha256 | 37 | 1 | tools/lib/ld-musl-aarch64.so.1 |
| root.sha256 | 428 | 183 | bin/ash |
| boot/boot.sha256 | 7 | 0 | — |
| launcher.sha256 | 32 | 1 | tools/lib/ld-musl-aarch64.so.1 |

第 366 行调用校验时先遇到 bundle 中的链接，分区操作在这之后。即使单独处理了第一处，写入后的 root 回读和重新挂载校验也会遇到同类问题。固件包的防火墙硬件卸载配置为开启，仓库默认配置为关闭，运行效果仍需实测。

## 在电脑上复核和构建

Python 3.10+，仅依赖标准库。输入为 GUI v1.3 的原始离线 ZIP，或同时包含原始 sr7420-usb44-launcher.tar.gz 与 sr7420-usb44-offline.tar.gz 的目录。只支持上述固定版本。

```sh
python prepare.py /path/to/original.zip
python prepare.py /path/to/original.zip --out candidate
```

第一行只在内存检查和重建。第二行在新目录写出独立的候选启动器和 audit.json。脚本不连接设备、不执行安装器，也不修改原包。不要用候选包冒充原版交给 GUI，GUI 的官方摘要检查应当保留。

修复仅针对两个固定清单。构建时校验原包摘要、原脚本摘要和四份清单。生成的校验函数固定 bundle 与 root 清单的摘要，逐跳核对已知链接的文本与最终路径，检查目标为根目录中的常规文件，再执行原有的逐文件哈希校验。其他文件仍拒绝符号链接。仅更新启动脚本及配套 launcher.sha256，原固件不变。生成器不会为未知版本创建候选包。

## 验证

```sh
python -B -m unittest discover -v
node --test test_view.cjs
```

Node.js 20+。设置环境变量 SR7420_INPUT 指向原始离线 ZIP 或双包目录可启用原包回归。POSIX 环境另测合成链接、替换、内容损坏与清单篡改。Windows 会跳过 POSIX 专项。实际原包应在隔离 Linux 目录中再运行下列测试，仅执行抽出的校验函数，不运行设备安装流程。

```sh
python verify_linux.py /path/to/original.zip
```

## LuCI 和开发路线

按 [SR7420 上游构建说明](https://github.com/liuchuhan1/sr7420-immortalwrt/blob/3d513ebc0171cfe74162b528b3ee8f3ba0450b86/docs/BUILD.md) 准备独立的 Linux 构建树。在 configure.py 后和 build_runtime.py 前运行 `python3 stage.py /path/to/immortalwrt`，新增菜单和视图，遇到已有文件会停止。体检页按频段、PCIe 路径和实际 WAN 映射检查，提示流量卸载与队列管理冲突，不修改路由设置。页面仅随自行构建的系统集成，候选启动器不包含该页面。

1. 先验证 Linux 和原厂 BusyBox 的校验行为，再使用备份过的独立测试介质确认安装、回读、外部管理和恢复。首次安装会清空目标 U 盘。原版无线默认开放，管理密码公开，测试需隔离网络。
2. 在实机对照验证四个端口、无线稳定性、双向转发、CPU 负载及 WOE/NPU 计数。Wi-Fi 7、Mesh 和性能优化以测量为准。
3. 独立评估冷启动、分区布局与恢复机制。未验证前不写内置闪存，也不要使用 SR7410 镜像、U-Boot 或校准数据。

## 来源与反馈

基于 [liuchuhan1/sr7420-immortalwrt](https://github.com/liuchuhan1/sr7420-immortalwrt)，参考 [OYang66/zte-sr7410-openwrt](https://github.com/OYang66/zte-sr7410-openwrt) 的硬件概览、策略检查与测试思路。profiles.json 只含默认网络配置节选及模拟状态。新增代码按 GPL-2.0-only 提供。上游文件授权各自适用。

反馈请注明硬件修订、原厂版本、测试阶段和脱敏错误信息。不要提交口令、MAC、序列号、完整日志、校准、私钥或设备备份。
