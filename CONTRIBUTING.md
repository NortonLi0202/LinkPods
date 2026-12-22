# 构建与维护

## 工具

主机检查与测试支持 Windows 和 macOS，需要 Python 3.10+、Git、JDK 17、Node.js。应用层构建需要 Android SDK platform android-36、build-tools 36.0.0。Windows 完整发布构建还需要 NDK 28.0.13004108。

### macOS 应用层开发

以 Apple Silicon 和 Homebrew 为例，安装工具后在当前终端设置环境变量。可将四行 `export` 加入 `~/.zprofile`，供后续登录终端使用。

```sh
brew install openjdk@17 python@3.13 node@24
export JAVA_HOME="$(brew --prefix openjdk@17)/libexec/openjdk.jdk/Contents/Home"
export ANDROID_HOME="$HOME/Library/Android/sdk"
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/platform-tools:$ANDROID_HOME/cmdline-tools/latest/bin:$PATH"
export PATH="$(brew --prefix python@3.13)/libexec/bin:$(brew --prefix node@24)/bin:$PATH"
python tools/project.py check
python tools/project.py test
```

在 SDK 目录安装上述平台和构建工具，按下文「本地依赖」第 2 步准备 JAR，再运行 `python tools/project.py build-app`。自定义 SDK 目录可传入 `--sdk "/path/to/sdk"`。该命令校验已提供的依赖，编译 Java、DEX 和资源，检查 ZIP 对齐，成功后更新 `apps/android/build/app-only/LinkPods-app-only-unsigned.apk`。失败时保留上一次成功产物。

该文件只用于检查应用层构建，不包含原生桥接及其配套资源，未签名，不能直接安装。构建过程不读取发布密钥，不操作设备。

### Windows 主机测试

```powershell
$env:JAVA_HOME = '<JDK17目录>'
$env:PATH = (Join-Path $env:JAVA_HOME 'bin') + ';' + $env:PATH
python tools/project.py check
python tools/project.py test
```

`check` 校验源文件、第三方来源清单和 Git 收录范围。缺少未上传的二进制依赖时会明确报告源码模式；若本地已经有依赖，则哈希错误仍会失败。`--with-local-inputs` 另外要求全部依赖已提供。主机测试不是实际耳机功能验收。

## 本地依赖

1. 按 third_party/payloads/manifest.json 准备四个精确版本输入。它们包括原 DFRoot APK、loader、适配模块和 Frida inject；不存在通用 root 二进制，无法保证别的固件适用。
2. 按 third_party/dependencies.json 下载 HiddenApiBypass6.2 的官方 AAR，校验源 AAR 哈希，将其中 classes.jar 放到 apps/android/lib/hiddenapibypass-6.2.jar，再校验 JAR 哈希。
3. 不把这些 APK/JAR/原生二进制加入 Git。构建不会隐式下载或接受哈希不符的替代文件。

third_party/sources 保留 APK 编译需要的源文件和模块对应补丁及上游提交。当前 APK 脚本不从头编译上游内核或生成适配模块；仍需清单中的本地模块输入。不要把对应源码记录误当成已提供完整独立内核构建环境。

## 签名

使用自己的签名身份，并在本地 `.local/signing/release.private.json` 配置以下字段；示例值必须替换：

```json
{
  "keyStore": ".local/signing/your-release.jks",
  "alias": "your-alias",
  "storePassword": "<本地密码>",
  "keyPassword": "<本地密码>"
}
```

配置和私钥只留本地，必须一起备份。更新已安装应用需要相同证书；不要为规避签名冲突擅自卸载或清除用户数据。缺少发布配置时构建失败，不自动生成测试密钥。

## Windows 完整发布构建

```powershell
python tools/project.py check --with-local-inputs
& .\apps\android\build.ps1 -SdkPath '<Android SDK目录>'
```

添加 `-Local3D` 后输出 `LinkPods-v2.0-SmartRouter-3D.apk`。仅需无 Root 的未签名直连包时使用 `python tools/project.py build-app --sdk <SDK目录> --local-3d`。

默认完整构建输出 apps/android/build/release/LinkPods-v2.0-SmartRouter.apk：lp.pods、2.0/code212、minSdk32、ARM64、debuggable=false。构建包含交叉编译、签名和载荷验证，不安装或运行 Root。Windows aapt2 使用临时目录输出 .flat 后链接，避免该资源集的 zip 输出崩溃。

图片及控件参考来源见 apps/android/UI_ASSET_NOTICES.md，通知随 APK 打包。原生高光和回弹是近似实现，不包含真实背景折射。

## 开发和归档

新任务从 main 派生 `<类型>/<英文 kebab-case>` 分支。提交前运行相应主机测试，不把编译成功当作耳机有声。不要提交私钥、凭据、原始设备日志、固件、个人设备标识或生成的安装包。

`python tools/project.py clean` 默认预览受管 build 输出；加 `--apply` 才删除。含密钥或链接的子项受保护。`snapshot` 用唯一 ID 归档应用源码和 APK，拒绝覆盖；本地 releases 不加入 Git。

## 提交 Issue

提交 Bug 报告或功能建议时，请尽量提供以下信息：

- **问题描述 / 功能目标**：说明预期行为与实际行为（或使用场景）
- **环境信息**：LinkPods 版本（含 build 号）、设备型号、Android / One UI 版本、AirPods 型号
- **运行路径**：直连 / 已有 Root 桥接 / 临时 Root（若涉及）
- **复现步骤**：按顺序给出最小可复现步骤，并附上脱敏后的关键日志或截图（不要上传含个人敏感标识的原始设备数据）

## 提交 Pull Request

1. 从 `main` 派生 `<类型>/<英文 kebab-case>` 分支，每个 PR 聚焦一类变更。
2. 同步维护相关文档：行为变更更新 `SPEC.md`，模块/边界变化更新 `ARCHITECTURE.md`，术语变化更新 `GLOSSARY.md`，变更记录更新 `CHANGELOG.md`。
3. 在 PR 说明中写清：解决的问题（关联 Issue，如 `Fixes #123`）、最终行为、已执行的验证命令及结果（至少包含 `python tools/project.py check` 与相关 `test`），并**明确列出未执行的检查**（例如真机听感、双向交接或跨设备验收）。
4. 审核回复统一遵循 [docs/reviews/PR-REVIEW-TEMPLATE.md](docs/reviews/PR-REVIEW-TEMPLATE.md)；审核过程中的日志、截图与轮次报告留在 PR 评论中，不写入 `docs/reviews/`。
