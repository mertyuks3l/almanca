"""Runs inside Piper's own environment, never imported by the app.

Reads one request per line, {"text", "slow", "path"}, writes the clip and
answers with {"path"} or {"path", "error"}.
"""

import json
import os
import sys
import wave

from piper_tts import PiperVoice, SynthesisConfig

SLOW = 1.5
SILENCE = 0.12  # seconds; a sleeping sound card swallows the first moment


def main():
    voice = PiperVoice.load(sys.argv[1])
    for line in sys.stdin:
        request = json.loads(line)
        reply = {"path": request["path"]}
        unfinished = request["path"] + ".part"
        try:
            speech = b""
            for chunk in voice.synthesize(request["text"], syn_config=SynthesisConfig(
                    length_scale=SLOW if request["slow"] else 1.0)):
                speech += chunk.audio_int16_bytes
            rate = voice.config.sample_rate
            silence = bytes(2 * int(rate * SILENCE))
            with wave.open(unfinished, "wb") as clip:
                clip.setnchannels(1)
                clip.setsampwidth(2)
                clip.setframerate(rate)
                clip.writeframes(silence + speech + silence)
            os.replace(unfinished, request["path"])
        except Exception as error:  # one bad text must not silence the rest
            reply["error"] = str(error) or type(error).__name__
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
