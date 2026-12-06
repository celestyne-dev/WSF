# Studio: saving, unsaved changes and recovering work

Applies to the **Pages editor** (About, Contact, legal policies and general pages) and, for field limits, the **Learning Program** form. Other editors follow in later updates.

## Knowing what is saved

The status line in the **Publishing** box always says one of:

| Status | Meaning |
|---|---|
| **All changes saved** · last saved … | the editor matches what WSF has stored |
| **Unsaved changes** | your work exists only in this browser |
| **Saving…** | the server hasn't answered yet |
| **Save failed** | nothing was saved. The reason is shown underneath. Your work is still in the editor. |
| **Newer changes exist on the server** | someone else, or you in another tab, saved this page after you opened it (see below) |
| **Unsaved draft recovered** | you restored work kept in this tab. Press **Save changes** to store it. |

Success messages appear only after WSF confirms the save.

## Saving and publishing

- **Save changes** stores your edits and **keeps the page's current status.** A published policy stays published.
- **Save and publish** puts a draft live.
- **Switch to draft (take offline)** removes a published page from the site. You're asked to confirm first.
- If saving works but publishing does not, the message says exactly that.

## Mark as reviewed

- **Mark as reviewed** records that the **saved** version was checked.
- It never changes the content or the effective date.
- It is **unavailable while you have unsaved changes.** Save first, then mark as reviewed.

## Leaving the editor

- **Clicking a Studio link** with unsaved changes asks: **Save and continue**, **Discard changes** or **Keep editing**.
- **Refreshing or closing the tab** shows the browser's own "Leave site?" warning.
- **If you leave anyway** (the browser's Back button, a refresh, an expired sign-in), the editor keeps a **safety copy in this browser tab.**
  - When you reopen the page, choose **Restore my unsaved changes** or **Discard them**.
  - If the page was saved since, you're told your copy is older.
- **The safety copy:**
  - lives only in this tab, and is removed when you save or discard, when the tab is closed, or after 7 days;
  - is never sent to WSF;
  - is visible only to your account.
  - **Don't rely on it:** save regularly.

## When a save fails

| Cause | What to do |
|---|---|
| **Expired sign-in** | Open WSF in a new tab and sign in. Come back to this tab (your work is still here) and press Save again. |
| **Network or server problem** | Try again when your connection or the site is back. |
| **Too large** | Very rarely, extremely long content exceeds the server's request limit. Split it, or contact the site administrator. |
| **Field errors** | The message names the field, for example "Learning outcomes: at most 12". |

## Someone else saved first

You'll see **"This page was saved by … after you opened it."** Your version is still in the editor, unsaved. Choose:
- **Load the newer version (discard mine):** shows their version.
- **Keep mine and replace theirs:** saves yours. Theirs stays in the revision history.

## Field limits shown before saving

**Pages:**
- title 200 characters;
- slug 140;
- internal name 200;
- meta description: about 160 characters show in search results (a guide, not a limit).

**Learning Programs:**
- Learning outcomes: up to **12**, 300 characters each;
- Skills: up to **12**, 60 characters each.

Counters show, for example, **8/12**. Saving is blocked, with everything you typed kept, until the list fits. Blank lines are ignored.
