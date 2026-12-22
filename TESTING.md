# Step 6: what to try by hand

The automated tests pass, but nobody has used the page yet. Tick a box when it works. If it does
not, write what happened under the line.

Use the throwaway project `PREVIEW_TEST` only. The page never changes a project, but a test
project is safer.

## Before you start

- [ ] Open Resolve, then the project `PREVIEW_TEST`, then a timeline with a few clips.
- [ ] Start the page with `python3 -m script_assistant`, and open the address it prints.
- [ ] The yellow notice "Development version" is at the top, and stays there when you scroll.

## A normal request

- [ ] Ask "Disable video track 1". The page shows what it is doing and counts the seconds.
- [ ] The preview says in plain words what would change. You understand it without the code.
- [ ] The change is highlighted in red, because it disables something.
- [ ] "Details" shows the function. "Show code" shows and hides the script.
- [ ] What the script says is in its own box, marked "NOT VERIFIED".
- [ ] Look in Resolve: video track 1 is still on. Nothing has changed.

## Questions and mistakes

- [ ] Ask "Color all the clips orange". The page asks: in a bin, or in the timeline?
- [ ] Ask for a marker at the playhead. Compare the preview with your request: is it right?
- [ ] Ask for something difficult. If no script can be written, the message is clear, and you can
      send the request without a script.

## Cancel and change

- [ ] Click "Cancel" while the model works. It stops quickly.
- [ ] Click "Change my request", edit the text and try again. The old request says "Replaced".

## Send to the TD

- [ ] "Send to TD" does not work until you answer "Does the preview match your request?".
- [ ] Send one with "Yes" and a comment. The comment is shown after sending.
- [ ] Send one with "No" and one with "Not sure". Each has a flag in the list.
- [ ] Make a preview, open another timeline in Resolve, then try to send. The page refuses, and
      asks for a new preview.
- [ ] Click "Preview again", then send. It works.

## When something is closed

- [ ] Quit Resolve and reload the page. A clear message says that Resolve does not answer.
- [ ] Quit Ollama and reload the page. A clear message says that Ollama does not answer.
- [ ] Open both again and click "Check again". The messages go away.
- [ ] Stop the page with Ctrl+C while the model works, then start it again. The request says
      "Interrupted".

## Languages and comfort

- [ ] Do one request in French. The French is natural, and timeline, bin, clip and marker stay in
      English.
- [ ] Switch between FR and EN. The same request stays open.
- [ ] Reload the page. Your requests are still in the list.
- [ ] Ask someone who does not write code to try one request. Note what they did not understand.
