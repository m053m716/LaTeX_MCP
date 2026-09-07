param(
    [Parameter(Mandatory=$true)]
    [string]$ProjectDir,

    [string]$Main = "main.tex",

    [ValidateSet("build", "clean")]
    [string]$Action = "build"
)

$ErrorActionPreference = "Stop"

$TeXBin = "C:\texlive\2025\bin\windows"
$LatexMk = Join-Path $TeXBin "latexmk.exe"
$PdfLatex = Join-Path $TeXBin "pdflatex.exe"

if (!(Test-Path -LiteralPath $LatexMk)) {
    throw "TeX Live 2025 latexmk not found at $LatexMk"
}
if (!(Test-Path -LiteralPath $PdfLatex)) {
    throw "TeX Live 2025 pdflatex not found at $PdfLatex"
}

$ProjectDir = (Resolve-Path -LiteralPath $ProjectDir).Path
Push-Location $ProjectDir

try {
    # LatexMk launches supporting TeX programs by name. Put this TeX Live
    # installation first so an older MiKTeX on PATH can never be selected.
    $env:PATH = "$TeXBin;$env:PATH"

    # TeX Live's Windows runscript.tlu assumes WINDIR exists when it builds
    # Ghostscript's font path. Some MCP hosts provide SystemRoot but omit
    # WINDIR, which otherwise fails before LatexMk can start.
    if ([string]::IsNullOrWhiteSpace($env:WINDIR)) {
        if ([string]::IsNullOrWhiteSpace($env:SystemRoot)) {
            $env:SystemRoot = "C:\Windows"
        }
        $env:WINDIR = $env:SystemRoot
    }

    # A read-only machine installation can lack the optional ls-R filename
    # database. In that case, let Kpathsea search the installed trees on disk;
    # writable formats and caches still go to the normal per-user trees.
    $FileDatabase = Join-Path $TeXBin "..\..\texmf-dist\ls-R"
    if (!(Test-Path -LiteralPath $FileDatabase)) {
        $UserHome = [Environment]::GetFolderPath("UserProfile").Replace("\", "/")
        $env:TEXMF = "{$UserHome/.texlive2025/texmf-config,$UserHome/.texlive2025/texmf-var,$UserHome/texmf,C:/texlive/texmf-local,C:/texlive/2025/texmf-config,C:/texlive/2025/texmf-var,C:/texlive/2025/texmf-dist}"
        $SupportTexmf = "C:/MyRepos/Python/LaTeX_MCP/texmf"
        $env:TEXINPUTS = "$SupportTexmf/tex//;C:/texlive/2025/texmf-dist/tex//;"
        $env:TFMFONTS = "C:/texlive/2025/texmf-dist/fonts/tfm//;"
        $env:MFINPUTS = "C:/texlive/2025/texmf-dist/fonts/source//;"
        $env:VFFONTS = "C:/texlive/2025/texmf-dist/fonts/vf//;"
        $env:T1FONTS = "C:/texlive/2025/texmf-dist/fonts/type1//;"
        $env:AFMFONTS = "C:/texlive/2025/texmf-dist/fonts/afm//;"
        $env:TTFONTS = "C:/texlive/2025/texmf-dist/fonts/truetype//;"
        $env:OPENTYPEFONTS = "C:/texlive/2025/texmf-dist/fonts/opentype//;"
        $env:ENCFONTS = "C:/texlive/2025/texmf-dist/fonts/enc//;"
        $env:TEXFONTMAPS = "$UserHome/.texlive2025/texmf-var/fonts/map//;C:/texlive/2025/texmf-dist/fonts/map//;"
    }

    if ($Action -eq "clean") {
        & $LatexMk -C -no-shell-escape $Main
    }
    else {
        & $LatexMk `
            -pdf `
            -interaction=nonstopmode `
            -file-line-error `
            -halt-on-error `
            -no-shell-escape `
            -synctex=1 `
            "-pdflatex=`"$PdfLatex`" %O %S" `
            $Main
    }

    $exitCode = $LASTEXITCODE
}
finally {
    Pop-Location
}

exit $exitCode
