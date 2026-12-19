using System;
using System.Diagnostics;
using System.Threading;
using System.Speech.Synthesis;
using System.Text;
using Windows.Foundation;
using Windows.Globalization;
using Windows.Media.SpeechRecognition;

public static class ByteLocalVoice {
    private static T WaitFor<T>(IAsyncOperation<T> op, int milliseconds) {
        var timer = Stopwatch.StartNew();
        while (op.Status == AsyncStatus.Started && timer.ElapsedMilliseconds < milliseconds)
            Thread.Sleep(25);
        if (op.Status == AsyncStatus.Started) {
            op.Cancel();
            throw new TimeoutException("Speech operation timed out.");
        }
        if (op.Status != AsyncStatus.Completed)
            throw new InvalidOperationException("Speech operation did not complete: " + op.Status);
        return op.GetResults();
    }

    public static string Run(bool probeOnly) {
        bool supported = false;
        foreach (var language in SpeechRecognizer.SupportedGrammarLanguages)
            if (language.LanguageTag == "en-US") supported = true;
        if (!supported) throw new InvalidOperationException("English phrase grammar not installed.");
        var recognizer = new SpeechRecognizer(new Language("en-US"));
        try {
            recognizer.Constraints.Add(new SpeechRecognitionListConstraint(
                new[] {"sample note", "ramzy sample note"},
                "byte-demo"));
            var compiled = WaitFor(recognizer.CompileConstraintsAsync(), 5000);
            if (compiled.Status != SpeechRecognitionResultStatus.Success)
                throw new InvalidOperationException("Could not compile the local phrase grammar.");
            if (probeOnly) return "Local English phrase grammar compiled. Microphone not started.";
            recognizer.Timeouts.InitialSilenceTimeout = TimeSpan.FromSeconds(7);
            recognizer.Timeouts.BabbleTimeout = TimeSpan.FromSeconds(4);
            var capture = recognizer.RecognizeAsync();
            Console.Error.WriteLine("Listening now - say: sample note");
            var result = WaitFor(capture, 12500);
            Console.Error.WriteLine("Windows speech: " + result.Status + ", confidence: " + result.Confidence);
            return result.Status == SpeechRecognitionResultStatus.Success
                && (result.Confidence == SpeechRecognitionConfidence.High
                    || result.Confidence == SpeechRecognitionConfidence.Medium) ? result.Text : "";
        } finally { recognizer.Dispose(); }
    }

    public static int Main(string[] args) {
        Console.OutputEncoding = new UTF8Encoding(false);
        try {
            if (args.Length == 1 && (args[0] == "probe" || args[0] == "listen")) {
                Console.WriteLine(Run(args[0] == "probe"));
                return 0;
            }
            if (args.Length == 2 && args[0] == "speak") {
                string message;
                switch (args[1]) {
                    case "verified": message = "Verified. The fictional note matches exactly."; break;
                    case "failed": message = "Failed. The fictional note could not be verified."; break;
                    case "denied": message = "Denied. No note was written."; break;
                    case "unknown": message = "Unknown. Do not retry automatically."; break;
                    default: return 2;
                }
                using (var voice = new SpeechSynthesizer()) voice.Speak(message);
                return 0;
            }
            Console.Error.WriteLine("Use probe, listen, or speak with a fixed outcome.");
            return 2;
        } catch (Exception e) {
            Console.Error.WriteLine("Local speech unavailable: " + e.GetBaseException().Message);
            return 1;
        }
    }
}
