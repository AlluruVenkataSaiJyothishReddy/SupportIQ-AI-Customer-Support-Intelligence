import { useEffect, useRef, useState } from "react";

// Speech recognition is not in TypeScript's browser types yet.
interface Recognition {
  lang: string;
  onresult: (event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
  onerror: (event: { error: string }) => void;
  onend: () => void;
  start: () => void;
  abort: () => void;
}
type Recogniser = new () => Recognition;

function recogniser(): Recogniser | undefined {
  const w = window as unknown as Record<string, Recogniser | undefined>;
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
}

const PROBLEMS: Record<string, string> = {
  "not-allowed": "The browser may not use the microphone. Allow it in the address bar.",
  "no-speech": "Nothing was heard. Try again.",
  "audio-capture": "No microphone was found.",
  network: "Speech recognition needs an internet connection.",
};

/** Turns speech into text. The text goes to `onText`, so it can be checked before sending. */
export function useDictation(onText: (text: string) => void) {
  const [listening, setListening] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const current = useRef<Recognition | null>(null);
  useEffect(() => () => current.current?.abort(), []);

  function start() {
    const Recognise = recogniser();
    if (!Recognise) return;
    const recognition = new Recognise();
    recognition.lang = navigator.language;
    recognition.onresult = (event) => onText(event.results[0]?.[0]?.transcript ?? "");
    recognition.onerror = ({ error }) =>
      error !== "aborted" && setProblem(PROBLEMS[error] ?? "Speech recognition failed. Try again.");
    recognition.onend = () => setListening(false);
    current.current = recognition;
    setProblem(null);
    setListening(true);
    recognition.start();
  }

  return {
    supported: recogniser() !== undefined,
    listening,
    problem,
    toggle: () => (listening ? current.current?.abort() : start()),
  };
}

export const canSpeak = () => "speechSynthesis" in window;

export function speak(text: string) {
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(new SpeechSynthesisUtterance(text));
}
