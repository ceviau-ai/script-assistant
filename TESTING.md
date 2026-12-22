# What to try by hand

Tick a box when it works. If it does not, write what happened under the line. An empty box means
that nobody has confirmed that exact line. "(Claude)" means that Claude tried it in a browser, on
a copy of the data and in `PREVIEW_TEST`: a person has not confirmed it.

Use the throwaway project `PREVIEW_TEST` only, and check its name in Resolve first. The pages
never change a project, but a test project is safer.

- [Step 6: assistant page](#step-6-assistant-page)
- [Step 7: TD inbox and library](#step-7-td-inbox-and-library)
- [Fixes after steps 6 and 7](#fixes-after-steps-6-and-7)

# Step 6: assistant page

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

# Step 7: TD inbox and library

## Before you start

- [ ] Stop the page with Ctrl+C if it is running, then start it again.
- [ ] Your earlier requests are still in the list.
- [ ] `data/` has a new file, `requests-v1-backup.sqlite3`. `git status` does not list it.
- [ ] As Assistant, send four requests: one with "Yes", one with "No", one with "Not sure", and one
      without a script.

## Roles

- [ ] As Assistant, there is no "TD inbox" link. Opening `/inbox` goes back to the requests.
- [ ] Choose TD at the top right. "TD inbox" appears.

## TD inbox

- [ ] The newest request is first. "No", "Not sure" and "without a script" have a flag.
- [ ] Each preview shows its project and timeline, in the list and on the page.
- [ ] "Approve" is blocked, and the page says that you have not opened the code. Click "Show
      code": that reason goes away.
- [ ] Send a request with an incomplete preview, for example "Delete the clips of video track 1,
      then the clips of video track 2". If the preview is incomplete, it has a flag and cannot be
      approved.
- [ ] Click "Reject" without a comment. It is refused. Add a comment: it works.
- [ ] Edit a script and write a function that does not exist. The checker gives the line and the
      reason, and "Approve" is blocked.
- [ ] Correct it. A new preview starts by itself. "Show the original code" still shows the
      assistant's script.
- [ ] Quit Resolve and edit a script. There is no preview, and "Approve" is blocked.
- [ ] Write a script for the request without one, then approve it.
- [ ] Preview a request on another throwaway project than the assistant. Both results are shown,
      with the two project names.
- [ ] Start typing a name and a description, then click "Preview again". What you typed is still
      there.

## Values

- [ ] A script with `VIDEO_TRACK = 2` at the top shows "Video track: 2", and "Piste vidéo : 2" in
      French.
- [ ] A script with the track number inside the code shows a warning, but can be approved.

## What the assistant sees

- [ ] As Assistant, the approved and rejected requests show the decision and the comment.
- [ ] If the TD changed the code, the page says so. The link opens the library.

## Library

- [ ] The script has a name, description, author, approver, date and Resolve version.
- [ ] Search for the same script with French words, then English words. Try a word that is not in
      the description.
- [ ] As Assistant, open the code and preview the script. There is no Edit, Withdraw or Run button.
- [ ] As TD, edit the script. As Assistant, the old version is still there. Approve the edit: the
      new version replaces it, and the old one is under "Versions".
- [ ] Withdraw the script. As Assistant, it is gone. As TD, "Show withdrawn scripts" shows it.
- [ ] Bring it back: it needs a new preview first.
- [ ] With a script in the library, ask for something similar. Is the new script better or worse
      than before? Write it down: the effect was not measured.

## Languages

- [ ] Do one approval in French. The French is natural.
- [ ] Switch between FR and EN in the inbox and the library. The same item stays open.

# Fixes after steps 6 and 7

## Preview

- [x] A marker after the end of the timeline: a red warning is at the top of the preview, with the
      timecode. (Claude)
- [ ] A clip placed after the end of the timeline: the same warning. Only an automated test, with
      a fake Resolve.
- [x] Ask "Ajoute un marker rouge à la fin de la timeline". The marker is on the last image, and
      there is no warning. (Claude: one try, with the real model)
- [ ] Really add that marker in `PREVIEW_TEST`: it is on the last image.
- [x] The position of a clip is a timecode, with the frame number after it. (Claude)
- [x] Ask to remove the color of a clip. The change has no red label. (Claude)

## Requests

- [x] Ask "Export an EDL of the timeline". The page says at once that the tool cannot do it. (Claude)
- [x] Ask "Lance le render". Same thing, in French. (Claude)
- [x] Ask "Mets tous les clips en orange and Exporte un EDL de la timeline". The page lists two
      tasks. The button of the first one makes a new request. (Claude)
- [x] Click "try anyway" on one of these requests. The work starts, or the "clip" question comes.
      (Claude)
- [ ] Write a few of your own requests. Is one of them stopped by mistake?

## Pages

- [x] With a request open, choose TD, then Assistant. Each time, the home page of that role opens,
      without an error. (Claude)
- [x] In the inbox, click "Reject" without a comment, and "Approve" without a name. The message is
      just under the buttons. (Claude)
- [ ] In the library, edit a script and click "Approve" without a name. The message is just under
      the button.
