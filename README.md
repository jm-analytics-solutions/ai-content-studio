# AI Content Studio

**[Leer en español](README.es.md)** · [What's new in 0.4.0-alpha.2](CHANGELOG.md) · [License](LICENSE)

Turn a folder of photos, clips or ideas into a script, a preview and a finished video with the AI assistant you already use. You decide what to keep, what to change and when to publish.

## Start with one request

Tell your assistant:

> Review and install AI Content Studio from https://github.com/jm-analytics-solutions/ai-content-studio. Reuse my existing tools. Ask before adding software or downloading models.

Open a new chat after installation. Try:

> I have six product photos. Plan a 15-second video, show me the script first and keep my original files untouched.

Studio proposes a script. Once you approve it, Studio can make a preview. Watch it and ask for changes or approve the final export. **Nothing is posted automatically.**

## Ask what would make it better

You don't need to know the tool names. Describe the problem:

| You say | Studio can suggest |
|---|---|
| “The music drowns out the voice.” | Rebalance the mix with FFmpeg. Keep the existing voice. |
| “The narrator sounds flat.” | Test a short line with the current voice, then consider Qwen3-TTS CustomVoice for more control over delivery. |
| “My new character needs an original voice.” | Compare local Kokoro voices or evaluate Qwen3-TTS VoiceDesign. |
| “I need subtitles.” | Check for Whisper and align the captions to the recorded words. |
| “Only change the ending.” | Reuse unchanged speech from the approved voice recipe and generate the new closing line. |

Studio checks what it can find, explains what's missing and suggests a small test before installation. **Qwen3-TTS is optional.** This version can recommend and detect it, but it doesn't run Qwen speech generation. [How tool recommendations work](INSTALL.md#choosing-optional-tools)

## Already using Studio? Update it

> Update AI Content Studio to v0.4.0-alpha.2. Check how it was installed, back up my private data, preserve my projects and test the update. Don't install optional tools.

**Pi users:** if `pi list` shows this GitHub package pinned to an older version, back up your data and any changes in the package folder, then run:

```sh
pi install git:github.com/jm-analytics-solutions/ai-content-studio@v0.4.0-alpha.2
```

Reopen Pi and check `pi list`. For a local folder or ZIP, [follow the update guide](INSTALL.md#update-uninstall-and-recovery) instead of installing a second copy.

## What you need to know

- **Privacy:** remembering your preferences locally and sharing relevant details with your AI model are separate choices. Both start off. No external workspace or account is required by Studio.
- **Requirements:** use an existing AI assistant and Python 3.13. Script planning needs no video software. Local video uses FFmpeg, Node.js and HyperFrames; voice and captions are optional.
- **Preview release:** tested with Pi on Windows x64. Full installation on macOS and Linux and live use with Codex or Claude Code still need validation.

[Installation](INSTALL.md) · [Project folders](docs/workspaces.md) · [Voice and character guide](docs/continuity.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Third-party licenses](THIRD_PARTY_NOTICES.md)
