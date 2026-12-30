# Figure Maker · 科研图片排版器

把一组实验图片排成论文对比图。在网格中插入新方法，调整行列标题，把同一块细节放大到整行图片，然后导出 PNG 或 JPEG。

**[打开网页版](https://xhowdonewd.github.io/ResearchFigureMaker/)** · [操作示例](BLOG.md) · [下载源码](https://github.com/xhowdonewd/ResearchFigureMaker/archive/refs/heads/main.zip)

![桌面浏览器中的合成示例](media/desktop.png)

## 三分钟排一张图

1. 打开页面，点击 **新建**。在布局中设置行列数和单张图的宽高。行列都支持 1 至 20。
2. 点击左上角的空格，或者点 **导入图片**。批量导入从选中位置按行填充，建议给文件名添加 01、02 等前缀。请核对浏览器提供的文件顺序。
3. 点画布上方或下方的列名、左侧的行名，在标题面板修改文字。清空行标题并把标题区宽度设为 0 可以消除左侧留白。
4. 选中某格，在布局中选择 **右侧插列**。后面的图片连同裁剪、放大框和标题一起移位。追加一列也可以直接增加列数。
5. 在 **图片** 面板选择放大范围，点 **框选区域**，用鼠标或手指在主图上拖出矩形。也可以为选中格嵌入一张单独的子图。
6. **保存工程** 下载包含原图的 `.sfig`，**导出图片** 生成用于论文的 PNG 或 JPEG。缩放预览不影响导出分辨率。

| 适配方式 | 适用情形 | 核对事项 |
| --- | --- | --- |
| 等比完整 | 检测框、坐标轴、色条都要保留 | 不同宽高比可能留白 |
| 等比填满 | 关注对齐的局部区域 | 可拖动裁剪，检查是否切掉边缘目标 |
| 拉伸至统一尺寸 | 已确认允许改变宽高比 | 可能改变目标形状，做定量比较时请慎用 |

## 浏览器与手机

网页使用原生 HTML、CSS、JavaScript 和 Canvas，不需要 npm、数据库或后端。下载仓库后保留 `docs` 中的三个文件，双击 `docs/index.html` 即可在桌面浏览器离线使用。也可以将整个 `docs` 放到静态网站。GitHub Pages 可从 main 分支的 /docs 发布，详见 [GitHub 官方配置说明](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)。

手机和平板建议访问网页链接。窄屏会将属性面板移到画布下方。用顶部的加减按钮调整视图，用标题面板编辑过小的文字。浏览器版在 Windows Chrome 和 390 × 844 触控模拟窗口测试过。macOS、iOS 和 Android 尚未做真机验证，文件选择、下载和字体可能因浏览器而异。

<details><summary>查看手机布局</summary>

<img src="media/mobile.png" width="300" alt="手机尺寸下的排版界面">

</details>

## 工程迁移与隐私

- 图片解码、绘制和下载都在本地完成。示例是程序生成的标量场，仅演示排版。
- 官方在线版使用 [Cloudflare Web Analytics](https://developers.cloudflare.com/web-analytics/) 统计页面访问。该服务会处理页面路径、来源、设备和性能等访问数据。工具不向统计服务发送图片、工程或文件名，不跟踪导入、编辑或导出操作。本地离线打开或部署到其他域名时不会加载统计脚本。
- 旧版桌面工程保存本机路径。推荐先用本仓库的桌面版打开，点击 **另存含图工程**，再在网页中打开。也可以在网页打开旧工程后选原图目录，存在歧义的同名文件需手动指定。
- 含图工程保留原始图片、基本文件名及图片自带的元数据。只发送成图时请直接分享导出的 PNG。含图工程比原图总大小通常多约三分之一，原始路径版工程请留备份。旧版 EXE 不支持内嵌图片。
- 推荐 PNG、JPEG 和 WebP。TIFF 等能否读取取决于浏览器，建议提前转换为无损 PNG。字体使用本地安装的字库，跨平台的字宽和换行可能不同。
- 网页单次导出限制为 6400 万像素、单边 16384 像素。设备可用内存和浏览器可能限制更低。大图请先保存工程，尝试 1× 导出。页面没有云端自动保存。
- 请只打开可信来源的工程。分享前核对每格的图片、来源、裁剪和方法名。

## 网页快捷键

| 操作 | Windows / Linux | macOS |
| --- | --- | --- |
| 复制、剪切、粘贴单元格 | Ctrl + C / X / V | ⌘ + C / X / V |
| 撤销、重做 | Ctrl + Z / Ctrl + Shift + Z | ⌘ + Z / ⌘ + Shift + Z |
| 保存、打开、导出 | Ctrl + S / O / E | ⌘ + S / O / E |
| 移动选择、清空单元格 | 方向键、Delete | 方向键、退格 |

表单输入框保留系统文本编辑快捷键。若浏览器占用某个快捷键，请用页面按钮。

## 桌面源码与 Windows 精简构建

在 Python 3.11 环境中，从仓库根目录运行以下命令。

```powershell
python -m pip install -r desktop/requirements.txt
python desktop/main.py
```

Windows x64 下构建便携目录和 ZIP。

```powershell
python -m pip install PyInstaller==6.22.3
.\desktop\build_lite.ps1
```

解压生成的 ZIP，保留整个目录和 `_internal`，运行 `ResearchFigureMaker.exe`。构建只保留 QWidget 编辑器需要的 Qt 组件，保留 PNG、JPEG、TIFF、WebP 和离屏测试支持。实测完整运行目录从 113.4 MiB 降至 63.6 MiB，ZIP 从 46.0 MiB 降至 26.0 MiB。不同 Python 发行版可能产生不同大小。

```powershell
python -m unittest discover -s tests
```

当前发布包含项目源码。PySide6、Qt、Python 和 PyInstaller 等依赖各自保留原许可。

