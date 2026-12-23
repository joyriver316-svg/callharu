$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$s=New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice("Microsoft Heami Desktop")
$folder=Join-Path (Get-Location) '.home/fresh19'
[IO.Directory]::CreateDirectory($folder) | Out-Null
$d=Get-Content tests/fresh19.json -Raw -Encoding UTF8 | ConvertFrom-Json
try {
foreach($group in $d.PSObject.Properties){
foreach($x in $group.Value){
 $name=Join-Path $folder ("q"+$x.index+".wav")
 $s.Rate=$x.rate
 $s.SetOutputToWaveFile($name)
 $s.Speak($x.question)
 $s.SetOutputToNull()
}
Write-Output $group.Name
}
} finally {$s.Dispose()}
