# Reads a UTF-8 JSON list of {file, text} and writes one WAV per entry with the Korean voice
# that ships with Windows. Called by measure/speech.py.
param([Parameter(Mandatory=$true)][string]$List)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$s=New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
 $s.SelectVoice("Microsoft Heami Desktop")
 foreach($x in (Get-Content $List -Raw -Encoding UTF8 | ConvertFrom-Json)){
  $s.SetOutputToWaveFile($x.file)
  $s.Speak($x.text)
  $s.SetOutputToNull()
 }
} finally {$s.Dispose()}
