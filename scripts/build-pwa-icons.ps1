# Build the app tile using the existing Callharu mascot and the environment badge.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$root = Split-Path -Parent $PSScriptRoot
$dir = Join-Path $root 'talk/pwa'
[void][IO.Directory]::CreateDirectory($dir)
$logo = [Drawing.Image]::FromFile((Join-Path $root 'shared/assets/logos/haru-logo.png'))
function Write-CallharuTile([int]$size, [string]$suffix, [bool]$development, [bool]$mask) {
    $bitmap = [Drawing.Bitmap]::new($size, $size)
    $g = [Drawing.Graphics]::FromImage($bitmap)
    $box = [Drawing.Rectangle]::new(0,0,512,512)
    $bg = [Drawing.Drawing2D.LinearGradientBrush]::new($box,[Drawing.Color]::White,[Drawing.Color]::FromArgb(207,239,255),70.0)
    $red = [Drawing.SolidBrush]::new([Drawing.Color]::FromArgb(225,24,48))
    $pen = [Drawing.Pen]::new([Drawing.Color]::White, 15)
    try {
        $g.SmoothingMode = 'AntiAlias'
        $g.InterpolationMode = 'HighQualityBicubic'
        $g.PixelOffsetMode = 'HighQuality'
        $g.ScaleTransform(($size/512.0), ($size/512.0))
        $g.FillRectangle($bg,$box)
        $width = if ($mask) { 362 } else { 438 }
        $height = [int]($width*$logo.Height/$logo.Width)
        $x = [int]((512-$width)/2)
        $y = [int]((512-$height)/2)
        if ($development) { $x -= 8; $y += 14 }
        $g.DrawImage($logo,[Drawing.Rectangle]::new($x,$y,$width,$height))
        if ($development) {
            # Keep the entire badge inside the central 80% safe circle of a maskable icon.
            if ($mask) { $g.TranslateTransform(347,165); $g.ScaleTransform(0.87,0.87) }
            else { $g.TranslateTransform(383,129) }
            $g.FillEllipse([Drawing.Brushes]::White,-83,-83,166,166)
            $g.FillEllipse($red,-74,-74,148,148)
            $g.DrawEllipse($pen,-25,-10,48,48)
            $g.DrawLine($pen,23,-42,23,44)
        }
        $variant = if ($development) { '-dev' } else { '' }
        $bitmap.Save((Join-Path $dir "haru$variant-$suffix.png"),[Drawing.Imaging.ImageFormat]::Png)
    } finally {
        $pen.Dispose(); $red.Dispose(); $bg.Dispose(); $g.Dispose(); $bitmap.Dispose()
    }
}
try {
    foreach ($development in $false,$true) {
        foreach ($size in 180,192,512) { Write-CallharuTile $size "$size" $development $false }
        Write-CallharuTile 512 'maskable' $development $true
    }
} finally { $logo.Dispose() }
