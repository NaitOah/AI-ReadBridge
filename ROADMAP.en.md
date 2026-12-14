# Roadmap

[Overview](README.md) · [Architecture](ARCHITECTURE.en.md) · [Test report](TEST-REPORT.en.md) · [Chinese edition](ROADMAP.md)

The maintainer confirmed the updated Chinese X Quick Share shortcut on one iPhone. The next priority is to verify the English workflows end to end and measure how often people can hand off a complete article without extra steps.

## Next device checks

| Scenario | What to verify |
| --- | --- |
| Share from X on iPhone | Test a standard post, a long post, an X Article and a photo set. Record input types, first-run prompts and repeat-use taps. Check the file name, format, opening and closing text, and image order in the receiving app. |
| Finish or cancel | Exercise text, Markdown, clipboard and optional OCR. Check that the progress indicator clears on completion and cancellation. If a destination is missing, save the file and attach it manually. |
| Change networks | Compare cellular and Wi-Fi. Test a mirror outage and an offline Mac separately. Verify that each shortcut explains what the user can try next. |
| Read screenshots | Use authorized multilingual examples. Check photo order, repeated text, blank images and failed recognition. Keep the original image links for comparison. |

## Extraction and sharing

- Expand the [public test cases](docs/CASES.en.md) with short and edited articles, unavailable media, access notices and multilingual threads. Compare fallback output with independent source evidence where possible.
- Identify the specific reply with a missing quote before sharing. Preserve readable passages and warnings when only part of an article loads.
- Evaluate a native iOS Share Extension if device tests expose an input or attachment limitation that Shortcuts cannot handle. The source app still determines what it shares.
- Keep public links optional. Before recommending external access, test HTTPS, rate limits, minimal logging, expiry and revocation. Use an explicitly authorized temporary document to verify what a chat application actually reads.

The project remains local-first and single-user. New platforms should use the existing adapter interface.
