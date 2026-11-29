# 界面设计参考

本轮界面参考 [Hallmark](https://github.com/Nutlope/hallmark) 的 Rim 主题和应用界面规范。`src/tokens.css`、`src/base.css` 的部分基础规则改写自其脚手架。

以下为原项目许可。未引入其图片库或第三方字体文件。

MIT License

Copyright (c) 2026 Hallmark contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Mars globe texture

Solar System Scope supplies the 2K Mars surface map under CC BY 4.0. The globe uses a WebP encoding of the same map and keeps the original JPEG as a fallback. [Original texture](https://www.solarsystemscope.com/textures/) · [License](https://creativecommons.org/licenses/by/4.0/)

## CTX orbital imagery

The close-up globe streams the Global CTX Mosaic of Mars, V01. Imagery credit goes to NASA/JPL/MSSS and the Caltech Murray Lab. Esri hosts the tiled map service. The source mosaic has a native sampling of approximately 5 m/pixel and extends from 88°S to 88°N with local gaps. The client requests visible tiles in the Mars 2000 geographic coordinate system and keeps a bounded in-memory cache. [Murray Lab](https://murray-lab.caltech.edu/CTX/) · [Dickson et al. (2024)](https://doi.org/10.1029/2024EA003555) · [Layer, credits and service terms](https://www.arcgis.com/home/item.html?id=30c4acfe36284b1784bf07d5d73f9e4d)
