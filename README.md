# 艺术作品三要素终端练习

这是一个只用 Python 标准库的终端练习项目，题库与图片来自《英语期末(3).docx》。每次随机显示一幅作品，要求在终端依次输入：

1. 作品名称
2. 创作者
3. 创作时间

三项全部正确才算完成一遍；同一幅作品累计正确输入三遍后，才会随机进入下一幅。

如果任意一项答错，程序会立即显示这幅作品的完整正确答案，并把当前作品的进度清零。之后必须对照答案，把三项完整、正确地重新输入三遍；这三遍中只要再错一次，仍会再次显示答案并从零开始。

## 运行

在 PowerShell 或 PyCharm 终端中执行：

```powershell
cd C:\Users\HW\PyCharmMiscProject\英语练习
python main.py
```

程序会调用系统默认图片查看器打开随机图片，输入和判题都在原来的终端中完成。图片文件名使用不含答案的编号，不会通过文件名泄露作品身份。

按 `Ctrl+C` 可以随时退出。

## 判题约定

- 答案使用文档中的英文。
- 不区分大小写，多余空格不影响判题。
- 圆括号、逗号、句点、连字符和全角/半角标点等排版差异不影响判题。
- 法语、意大利语姓名中的重音符号可以省略，例如 `Honoré` 可以输入为 `Honore`。
- 近似年代可写为 `c. 1818`、`ca. 1818`、`circa 1818` 或 `about 1818`；带 `CE`、`BCE` 的年代也接受 `C.E.`、`B.C.E.` 等写法。
- 部分合理别名也会被接受，例如 `Raphael Sanzio`、`Raffaello Sanzio`、`Vespasian and Titus`。
- 缺少关键信息仍会判错，例如漏写作品名中的 `The`、只写创作者姓氏、漏写公元纪年，或写错年份。

## 项目结构

```text
英语练习/
├── main.py             # 终端练习程序
├── artworks.json       # 12 幅作品的名称、创作者、时间和可接受答案
├── test_main.py        # 自动化测试
├── README.md           # 使用说明
└── assets/
    ├── artwork_01.png
    ├── artwork_02.png
    └── ... artwork_12.png
```

## 可选参数

只在终端显示图片路径、不调用系统图片查看器：

```powershell
python main.py --no-open
```

使用另一份同格式题库：

```powershell
python main.py --data .\artworks.json
```

运行测试：

```powershell
python -m unittest -v
```
