# 简转文件工作台

《AI：从零精通 DeepSeek》综合作业 · 选题二 软件开发

简转是离线 Windows 文件工具，提供图片转格式、图片合成 PDF、PDF 合并与抽页、PDF 文字层提取、CSV/JSON 转换及 JSON 格式整理。界面、图标和处理流程独立设计。功能调研参考 FlyingMouse Format；没有复制其源码或资产。第三方库许可见 THIRD_PARTY_NOTICES.txt。

## 使用成品

从[1.0.1发布页](https://github.com/Lzt-arch/deepseek-lesson-projects-and-coursework/releases/tag/jianzhuan-v1.0.1)下载EXE并打开。选择任务 → 添加文件 → 设置参数 → 选择输出文件夹 → 开始。无需 Node、Python、模型密钥或网络。输出自动添加“_简转”，同名递增，不覆盖原文件。处理清单可从界面导出。

## 开发环境与运行

Windows x64，Node.js 24 LTS，pnpm 11.25.0。PowerShell 进入本目录：

```powershell
npm install -g pnpm@11.25.0
pnpm install --frozen-lockfile
pnpm run setup
pnpm start
```

`setup`下载 Electron 运行时，首次配置需要联网。若构建下载受网络限制，可使用 Electron 和 electron-builder 官方支持的镜像环境变量；下载包仍需进行校验。不要关闭 TLS 或校验。

## 测试与构建

```powershell
pnpm test
pnpm test:desktop
pnpm build
```

`test`运行52项底层用例。`test:desktop`启动真实 Electron，生成虚构样例并验证15个桌面场景；输出保存在 test-output，不要与成品一起提交。桌面测试会替换文件对话框返回值，实机视频另行验证原生操作。`build`输出 dist/简转.exe。便携版本没有代码签名，不把签名与功能验证混为一谈。

## 结构

`main.cjs`负责权限与调度；`preload.cjs`提供受控桥；`ui/`为界面；`policy.cjs`校验约束；`engine.cjs`实现转换与不覆盖保存；`worker.cjs`运行任务；`tests/`为可重跑用例。`pnpm-lock.yaml`锁定依赖，node_modules不随源码交付。

## 数据语义与限制

仅支持静态图片与UTF-8文本。JPG透明底填白；PDF文字提取不是OCR；CSV转JSON单元格保留字符串；JSON转CSV只接受平面对象数组，可能为公式文本添加单引号。大编号应写字符串，普通小数仍遵循双精度语义。最多60个文件、单文件128MiB、批次512MiB，文本16MiB、图像3200万像素、PDF300页。取消等待当前底层步骤结束，已完成结果保留。详见需求说明与架构设计。

## AI协作与过程记录

DeepSeek真实参与两轮框架与函数修订，模型返回及反例复核见[ai-defects目录](../ai-defects/)。初测47项46通过1失败，修复后52项通过。15项桌面场景在源码及打包目录模式通过。其余实现、测试与文档整理使用AI编程助手辅助；原始模型建议没有直接当作安全结论。

项目成员：刘子腾（24040411）。课程仓库：https://github.com/Lzt-arch/deepseek-lesson-projects-and-coursework/tree/main/comprehensive-assignment

## 1.0.1 修复

便携启动改为每次使用独立的临时目录，避免重复打开时，后一个启动器删除仍在使用的处理组件。文件拖放改为在预加载层读取本地路径，跨隔离桥只传普通记录。工作线程启动异常保存诊断日志，错误提示不再误导为图片太大。

新增实际便携EXE回归，检查首次真实JPEG转换、两次重复启动后继续处理、原生文件拖放和输出解码。构建后执行 `pnpm test:portable`，默认生成虚构测试图片，结果保存在 test-output/portable。旧的15项桌面场景和52项底层测试均保留并通过。测试模式的调试端口仅由测试脚本临时启用。
