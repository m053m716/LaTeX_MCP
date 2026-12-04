# Usage:
#   build-latex.ps1 -ProjectDir C:\proj                      # main.tex, or the single root .tex with \documentclass
#   build-latex.ps1 -ProjectDir C:\proj -Main transport_technical_note.tex
#   build-latex.ps1 -ProjectDir C:\proj -Main transport_technical_note    # .tex is appended
#   build-latex.ps1 -ProjectDir C:\proj\transport_technical_note.tex      # directory and main file in one path
param(
    [Parameter(Mandatory=$true)]
    [string]$ProjectDir,

    [string]$Main = "",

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

# A .tex file given as ProjectDir supplies both the directory and the main file.
if (Test-Path -LiteralPath $ProjectDir -PathType Leaf) {
    if ([System.IO.Path]::GetExtension($ProjectDir) -ne ".tex") {
        throw "ProjectDir must be a directory or a .tex file: $ProjectDir"
    }
    if ([string]::IsNullOrWhiteSpace($Main)) {
        $Main = Split-Path -Leaf $ProjectDir
    }
    $ProjectDir = Split-Path -Parent $ProjectDir
}

function Resolve-MainFile {
    param([string]$Dir, [string]$Requested)

    if ([string]::IsNullOrWhiteSpace($Requested)) {
        if (Test-Path -LiteralPath (Join-Path $Dir "main.tex") -PathType Leaf) {
            return "main.tex"
        }
        # No main.tex: use the single top-level .tex file that declares a document class.
        $candidates = @(Get-ChildItem -LiteralPath $Dir -Filter *.tex -File |
            Where-Object { Select-String -LiteralPath $_.FullName -Pattern '^\s*\\documentclass' -Quiet })
        if ($candidates.Count -eq 1) {
            return $candidates[0].Name
        }
        if ($candidates.Count -eq 0) {
            throw "No main.tex and no top-level .tex file containing \documentclass in $Dir. Pass -Main <file>.tex."
        }
        $names = ($candidates | ForEach-Object Name) -join ", "
        throw "No main.tex and several candidate main files in ${Dir}: $names. Pass -Main <file>.tex."
    }

    $candidate = $Requested.Trim()
    if ([System.IO.Path]::GetExtension($candidate) -eq "") {
        $candidate = "$candidate.tex"
    }
    $full = if ([System.IO.Path]::IsPathRooted($candidate)) { $candidate } else { Join-Path $Dir $candidate }
    if (!(Test-Path -LiteralPath $full -PathType Leaf)) {
        throw "Main file not found: $full"
    }
    $full = (Resolve-Path -LiteralPath $full).Path

    # latexmk runs inside the project directory, so pass a path relative to it.
    $prefix = $Dir.TrimEnd("\") + "\"
    if (!$full.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Main file $full is outside the project directory $Dir"
    }
    return $full.Substring($prefix.Length)
}

$Main = Resolve-MainFile -Dir $ProjectDir -Requested $Main
Write-Host "build-latex: project '$ProjectDir', main file '$Main'"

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
