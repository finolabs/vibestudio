# Contributing

Bug reports, fixes and new checks are welcome. So are failures: a film the checks judged wrongly is worth more than a new feature.

## Before you open a change

1. Open an issue first for a new skill, a new check or a change in what a check reports.
2. Keep the change small. The scripts use the Python standard library only.
3. Start a behaviour change from a test that fails for the reason you are fixing.
4. Run the tests you touched, then the whole suite, from the root of the repository:

   ```bash
   python3 -m unittest discover -s tests
   ```

   They need `ffmpeg` and `ffprobe` on the PATH. No test calls a model provider.
5. Update the README in the same change when what a user sees or does changes.

## Rules for content

- English everywhere, except where another language is what a test is about.
- No real company, product, film or person in examples or fixtures. Invent them. A rule may name the published source it comes from.
- A craft rule names its source, or is tagged as having none.
- The version lives in `.claude-plugin/plugin.json`; the other two manifests copy it.
- Never add a key, a recorded provider answer that holds someone's data, or a clip you have no right to share.

Write commit messages that start with a verb: "Refuse a linked output folder". By taking part you agree to the [Code of Conduct](CODE_OF_CONDUCT.md), and you license your contribution under the repository's [MIT license](LICENSE).
