# What to try by hand

Tick a box when it works. If it does not, write what happened under the line. An empty box means
that nobody has confirmed that exact line. "(Claude)" means that Claude tried it in a browser, on
a copy of the data and in `PREVIEW_TEST`: a person has not confirmed it.

Use the throwaway project `PREVIEW_TEST` only, and check its name in Resolve first. Steps 6 and 7
never change a project. **Step 8 does: a test run adds a copy of the timeline.
Step 9 does too: a real run adds a bin and subclips.**

- [Step 6: assistant page](#step-6-assistant-page)
- [Step 7: TD inbox and library](#step-7-td-inbox-and-library)
- [Fixes after steps 6 and 7](#fixes-after-steps-6-and-7)
- [Step 8: test runs](#step-8-test-runs)
- [Step 9: real runs](#step-9-real-runs)
- [With postflow](#with-postflow)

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

# Step 8: test runs

**Tested live by Claude in PREVIEW_TEST, not yet tried by a person.**

Everything here was built with a fake Resolve. In the real one, Claude ran
the live tests below on 2026-12-23.

On the page, with the real Resolve and the real model, Claude tried two requests the same day:

- [x] Color the first clip of video track 1 blue: from the request to the deletion of the copy, all
      clean. (Claude)
- [x] Delete the last clip of video track 1, which has linked audio: the warning is there, and the
      test on the copy is clean. (Claude)
- [x] Delete the copy of that second test. The project is back to its earlier state. (Claude)

In that second test, Resolve took more than 3 minutes to make and open the copy, instead of about 2
seconds. The Mac had 9% of its memory free, with the model still loaded. The tool now unloads the
model before each test. The same request, tried again from the page with 10% free before the unload,
took 1.4 seconds for the copy. So memory is the probable cause, but one try does not prove it.

The model is also unloaded before each preview. Tried once on the page, on 2026-12-23: the first
preview after the model wrote the deletion script took about 1 second, at the first try. (Claude)

- [ ] If Resolve does not answer a preview in 60 seconds, the tool tries once more by itself. Only
      tried with a fake Resolve.
- [ ] After a preview that works, the "To fix" box about Resolve is gone.
- [ ] If memory is low, the page warns you before the test, and you can continue or stop. Only tried
      with a fake Resolve.
- [ ] If the copy takes more than 15 seconds, the page says that Resolve is still working. Only
      tried with a fake Resolve.

## Live tests, in this order

Each one really changes `PREVIEW_TEST`, so the owner of the project must agree first. Save the
project, and turn Live Save off. The timeline needs clips with linked audio on video track 1, and a
marker.

- [x] `python3 -m evaluation.live_test_run copy`: no change at all. The comparison is clean.
      (Claude: twice in a row on 2026-12-23, after two fixes. The first try was not clean.)
- [x] `python3 -m evaluation.live_test_run marker`: one marker on the copy, and nothing else.
      (Claude)
- [x] Each other step of the list, one at a time. 29 functions are allowed. `SetClipsLinked` stays
      refused, and so does ripple deletion, which was not tested. (Claude)
- [ ] After each one, look in Resolve: the copy is gone, and the original timeline is open.
- [x] After a deletion, the "Usage" of the source clips goes back to what it was. (Claude)

## Before you start with the page

- [ ] Restart the page. `data/` has a new file, `requests-v2-backup.sqlite3`. Your requests are
      still there.
- [ ] As TD, edit a script to delete a clip with `rippleDelete` set to `True`. "Test on a copy"
      refuses it, and says why.
- [ ] Ask to delete a clip that has linked audio. The preview says in red that its audio would stay.
- [ ] As TD, write a script that changes the `customData` of a marker. The preview shows the old and
      the new value.

## A normal test

- [ ] Click "Test on a copy". The page reminds you to save, and says that the copy stays.
- [ ] The page shows the progress. At the end, Resolve is on the original timeline.
- [ ] You understand the result without help. Open the copy in Resolve: it is what the page says.
- [ ] Move a clip that has linked audio. The result says what happened to the audio.
- [ ] Click "Keep the copy". It is still in the project, and can still be deleted later.
- [ ] Delete a copy. The page asks for a confirmation first.
- [ ] Change a clip on a copy by hand, then delete the copy. The page names your change and asks
      again.

## Problems

- [ ] Cancel during a test. Resolve goes back to the original, and the page says what was done.
- [ ] Open another timeline during a test. The script stops, and the page says why.
- [ ] Ask for a flag on a clip. The test is refused, with the reason.
- [ ] Stop the tool with Ctrl+C during a test. Resolve is on the original timeline.

## Inbox and library

- [ ] As TD, a request shows the assistant's test. Test it yourself: both results are listed.
- [ ] As Assistant, test a script from the library.
- [ ] Do one test in French. The French is natural.

# Step 9: real runs

**The live tests were done in PREVIEW_TEST. The page was only tried with a fake Resolve.**

On 2026-12-23, with Resolve 21.2.1, on a timeline of 24 fps (Claude):

- The `endFrame` of a subclip is its last frame. The tool takes Out as the last frame included too, but
  this was not checked in the real one. The end of a timeline clip and its source end are the frame
  after the last one. Source frames count from 0, also for a file whose timecode does not start at
  zero.
- The frame numbers in the picture of a 23.976 fps camera file agree with the preview: 147 at In, 241
  and 357 at the end of its two clips.
- `one` made a subclip of 10 frames, with the right timecode, and nothing else changed. The undo
  removed it with its bin, but left the bin `Master` open instead of the earlier one. The playhead had
  also moved, for a reason that is not known. After a fix for the bin, a second try was clean: 585
  values, none different, with the same bin and playhead.
- `script` made the 5 subclips that were expected, in a new bin, and nothing else changed. A person
  checked the first picture of each video subclip. Their undo was then clean.

## Live tests, in this order

Only in `PREVIEW_TEST`, and only after the owner of the project agreed. Save the project, and turn
Live Save off. The open timeline needs an In and an Out, and between them:

- a clip that crosses In, and one that crosses Out;
- a camera file whose timecode does not start at zero;
- a separate WAV sound file;
- a clip with another frame rate than the timeline;
- a clip with linked sound, and the sound alone of a video file;
- if possible, a title, a multicam clip, a speed change, and a clip that is already a subclip.

- [x] `python3 -m evaluation.live_real_run read`: changes nothing. Compare each answer with Resolve:
      are In and Out right, and is the last frame included? Is the source start counted from 0 for the
      file whose timecode does not start at zero?
- [ ] Remove Out, and start `read` again: what is the answer?
- [x] `python3 -m evaluation.live_real_run one`: one subclip of exactly 10 frames, then the undo. The
      project is as before.
- [x] `python3 -m evaluation.live_real_run script`: only the new bin and its subclips were added.
- [ ] For each subclip, look at the first and the last image. They are the same pictures as on the
      timeline, with the same source timecode. The WAV has the same sound and timecode.
- [x] `python3 -m evaluation.live_real_run undo`: the project is as before.
- [x] Then write the proof in `script_assistant/realrun_rules.py`.

## On the page

- [ ] Restart the page. `data/` has a new file, `requests-v3-backup.sqlite3`. Your requests are still
      there.
- [ ] As TD, put the subclip script in the library through the inbox, like any other script.
- [ ] As Assistant, click "Run for real". The project, the timeline, the bin, the subclips and the
      clips that will NOT be included are right, and easy to understand.
- [ ] Without In or Out, nothing runs, and the page says why.
- [ ] Move a clip after the preview, then confirm. Nothing runs, and the page says why.
- [ ] Run it. The bin that was open is open again.
- [ ] Cancel during a run. The page says what was added, and offers Undo.
- [ ] Use a subclip in a timeline, then Undo. It refuses, and names the subclip.
- [ ] Undo a run. Only its bin and its subclips are gone.
- [ ] Do one run in French. The French is natural.

# With postflow

**Only tried with a fake postflow, a fake model and a fake Resolve.** The pages were looked at in a
browser that way: light, dark, French, English and a narrow window (Claude).

## Before

- [ ] Make a backup: `python3 -m script_assistant backup "/path/of/an/existing/folder"`.
- [ ] Start the tool alone, as before. `data/` has a new `requests-v3-backup.sqlite3` if it was not there
      yet, and your requests and your library are still there.

## On the server, with the real postflow

- [ ] Set it up as in the README. Opening `http://127.0.0.1:8765/script/` directly is refused.
- [ ] As an assistant, open "Script Assistant" from the menu. It is on the right, below
      the header of postflow, and the menu shows that it is open.
- [ ] Change the language and light / dark with the buttons of postflow. This part follows.
- [ ] As a coordinator, open `/script/`. It is refused.
- [ ] As an assistant, type `/script/inbox` in the address. It is refused.
- [ ] As a boss, send a request, then try to approve it. It is refused, and the page says why.
- [ ] Log out in another tab, then click something. The login page opens.

## Resolve, with `"station": "local"`, in `PREVIEW_TEST` only

- [ ] On the server itself, make a preview.
- [ ] **From another computer, the page says that Resolve is not available, and nothing can start.** This
      is the most important line: it proves that postflow sends the right `X-Postflow-Local`.
- [ ] From the other computer, send a script without a preview. The TD sees the flag.
- [ ] On the server, run an approved script as an assistant, then Undo.

## Memory

- [ ] After a script is written, `ollama ps` is empty.
- [ ] With heavy programs open, ask for a script. If there is no room, the message is clear.
