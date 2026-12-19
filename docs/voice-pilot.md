# Optional Windows speech helper

The text demo needs only the existing Python environment. Audio adds a
small .NET Framework executable built from scripts/ByteLocalVoice.cs. It
uses the on-device English (US) phrase grammar and Windows speech synthesis.
The fixed modes are probe, listen once, and speak a known result. Probe does
not use the microphone. No startup task, device setting change, or cloud
speech is needed.

In Windows PowerShell, set $source to the absolute File Explorer path of
scripts\ByteLocalVoice.cs in your reviewed checkout, then run:

    Add-Type -AssemblyName System.Speech
    $framework = [Runtime.InteropServices.RuntimeEnvironment]::GetRuntimeDirectory()
    $metadata = Join-Path $env:windir 'System32\WinMetadata'
    $runtime = [Reflection.Assembly]::Load('System.Runtime, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b03f5f7f11d50a3a').Location
    $speech = [System.Speech.Synthesis.SpeechSynthesizer].Assembly.Location
    $outDir = Join-Path $env:LOCALAPPDATA 'ProjectBYTE\VoicePilot'
    New-Item -ItemType Directory -Force -Path $outDir | Out-Null
    $out = Join-Path $outDir 'ByteLocalVoice.exe'
    $refs = @('/reference:System.dll', "/reference:$runtime", "/reference:$speech")
    $refs += @('Windows.Foundation.winmd','Windows.Globalization.winmd','Windows.Media.winmd') | ForEach-Object { "/reference:$(Join-Path $metadata $_)" }
    & (Join-Path $framework 'csc.exe') /nologo /target:exe "/out:$out" @refs $source
    if ($LASTEXITCODE -ne 0) { throw 'Voice helper did not build.' }
    & $out probe

If Windows policy blocks this compiler or the resulting app, stop and use
text mode. Do not weaken that policy. If probe succeeds, convert the helper
path to a WSL path with wslpath -u and pass it as BYTE_VOICE_HELPER. The
live demo listens only after you press Enter.

The verified result proves the local in-memory note exercise, not real Windows
file creation, open-ended dictation, or production speech reliability.
