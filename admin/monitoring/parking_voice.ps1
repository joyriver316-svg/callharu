# Local Korean SAPI worker. Input is base64 UTF-8 text, never PowerShell code.
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech
$speaker = [System.Speech.Synthesis.SpeechSynthesizer]::new()
try {
    $speaker.SelectVoice("Microsoft Heami Desktop")
    $format = [System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(24000,16,1)
    $speaker.Rate = 1
    [Console]::WriteLine("ready")
    while ($null -ne ($line = [Console]::ReadLine())) {
        $buffer = [System.IO.MemoryStream]::new()
        try {
            $phrase = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($line))
            $speaker.SetOutputToAudioStream($buffer,$format)
            $speaker.Speak($phrase)
            $speaker.SetOutputToNull()
            [Console]::WriteLine([Convert]::ToBase64String($buffer.ToArray()))
        } finally {
            $buffer.Dispose()
        }
    }
} finally {
    $speaker.Dispose()
}
