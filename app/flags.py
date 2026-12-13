"""
flags.py - Feature flags: new things are switched on for the owner and the admins first, then for everyone.

WHAT THIS FILE DOES
    * FLAGS is the list of things that can be switched (a new screen, a new model, a tour). Add one line there when a new feature is built, and ship the feature
      behind it: nobody but you sees it until you widen its audience in Admin > Previews.
    * An audience is one of: off (nobody, a quick way to roll something back), owner (only the PC owner), admins (the owner and every admin) or everyone.
    * The choices are kept in flags.json in the data folder. Nothing here needs a restart.
"""
# json reads and writes flags.json; re is for matching version numbers; os is for files; threading gives us a lock so two requests cannot save at once;
# time gives the clock that scheduled publishing compares against.
import json
import re
import os
import threading
import time

# The four possible audiences, from the narrowest to the widest. A feature is shown to a person only if their kind of account is inside its audience.
AUDIENCES = ("off", "owner", "admins", "everyone")
# The same four audiences as the words shown on screen (the keys above are what is stored in flags.json).
AUDIENCE_NAMES = {"off": "Off", "owner": "Owner", "admins": "Admins", "everyone": "Everyone"}

# id, what the owner sees, what it does, and where it starts. New features start with the owner and the admins, never with everyone: the owner publishes
# each one when it is ready (tests/test_release_gate.py fails if a flag starts at "everyone"). New models do the same through "status": "preview".
# Each entry is a dict (a small record) with: "id" (the short name the code uses), "title" and "desc" (shown in Admin > Previews) and "default" (the audience
# used until the owner picks another one). Further down, a loop adds "model" and "kind" to every entry.
FLAGS = [
    {"id": "welcome_tour", "title": "Welcome tour", "desc": "The animated introduction and walk-through people see the first time they sign in (and can replay in Settings).", "default": "admins"},
    {"id": "violet_theme", "title": "Violet look", "desc": "The whole chat app and the sign-in screen in electric violet instead of amber: buttons, the message box, glows and the Emvryx logo. Each model's logo keeps its own colour.", "default": "admins"},
    {"id": "modern_look", "title": "Modern look", "desc": "A newer look for the main chat: a floating glass sidebar and composer, the model speaking straight on the page, soft glow in the model's own colour, and ideas to try on the empty chat. Switch it off to go back.", "default": "admins"},
    {"id": "context_meter", "title": "Memory meter", "desc": "A ring by the message box (in chats and in VryxCode) that shows how full the model's memory (context window) is, with the details on a tap, and a \"Summarizing earlier messages\" line while a long chat is shortened to make room.", "default": "admins"},
    {"id": "whats_new", "title": "What's new in each model", "desc": "A \"What's new\" page for each new model, from the model picker: what is better than the version before, side by side with the measured numbers. The same points go into the release note when the model is published.", "default": "admins"},
    {"id": "vryxcode_effort", "title": "VryxCode: effort instead of models", "desc": "VryxCode shows no model picker: it uses Apogee 3 by itself (VryxCode 3 once it exists; until Apogee 3 is added, the best coding model that is ready), and the person picks only the effort: Quick, Balanced or Deep (Deep takes more steps and thinks before each one).", "default": "admins"},
    {"id": "vryxcode_full_agent", "title": "VryxCode: works like Claude Code", "desc": "VryxCode's agent the way Claude Code works (always on for VryxCode 3): it keeps going until the task is done (hundreds of steps instead of 12), runs the code and tests after each change and keeps fixing, reads 2,000 lines at a time, finds files and searches the code (glob, grep), replaces every match at once, and runs commands up to 10 minutes. Permissions as in Claude Code: commands that only look run freely, others ask, and \"always allow\" remembers that one command. In the isolated sandbox or on the cloud machine it has a real terminal (pipes, &&); on this PC it keeps the safe list of programs.", "default": "admins"},
    {"id": "vryxcode_update", "title": "VryxCode update", "desc": "The new VryxCode look: electric violet, the \"What should we build?\" home with starter templates and the phone-notification box, glass panels and the floating editor. Switch it off to get the earlier VryxCode look back. (The new tools, like keep or undo per file, search and second opinions, stay available.)", "default": "admins"},
    {"id": "vryxcode_suggest", "title": "VryxCode: suggested reply", "desc": "When VryxCode finishes, its message box shows a greyed-out suggestion for what to say next (as Claude does). Press Tab, or swipe right across the box on a phone, to fill it in; then send it or change it. Typing anything else ignores it.", "default": "admins"},
    {"id": "chat_house_rules", "title": "Emvryx 3: house rules in chat", "desc": "Until the Emvryx 3 models are retrained on Lessons 4, every chat message to them carries a short note on how to answer: answer exactly what was asked, never claim what the person did not say, no flattery, no emoji unless they use them, at most one exclamation mark, bring up remembered facts or other people only when they help, write commands and links out exactly, and say so when unsure. Only the model reads it.", "default": "admins"},
    {"id": "vryxcode_tour", "title": "VryxCode tour", "desc": "A walk-through that plays the first time someone opens VryxCode (WELCOME to VryxCode): describing what to build, effort (or models), Ask / Auto / Plan, how it checks and fixes its own work, permission questions, the preview, editor, keep or undo and rewind, slash commands, and the suggested reply. It shows only the VryxCode features switched on for that person. /tour plays it again.", "default": "admins"},
    {"id": "model_tours", "title": "Model welcome tours", "desc": "A walk-through for each new model that starts with \"WELCOME to Flare 3\" (or whichever model it is) and shows what that model adds compared with the one before it (a checklist, a slide for each, and the measured numbers side by side): its memory, pictures, faster replies, thinking. For the models VryxCode can use it goes on to VryxCode's features. It plays the first time someone picks the model (or opens the app after it arrives), and can be replayed from What's new. A preview model's tour reaches only the owner and the admins until the model is published.", "default": "admins"},
    {"id": "chat_fixes", "title": "Chat fixes (Oct 21)", "desc": "The overnight chat fixes: answers shown with real formatting (code blocks with a Copy button, tables, lists, links), no more answers cut off as \"looping\" at a table or a line of dashes, more room for long answers on the Emvryx 3 models with their own recommended settings (better facts and code), text that appears as fast as the model writes it, usage counted from what the model really read (an earlier part of the chat costs a tenth), more patience with very long chats, and a closer \"messages left\".", "default": "admins"},
    {"id": "photo_fixes", "title": "Photos, native (Oct 21)", "desc": "Photos go straight to an Emvryx 3 model that can see (no words-only reading first): a photo with no text in it is accepted whenever a model can look at it, it is turned the right way up, WebP, HEIC and other formats are converted to JPEG or PNG (the model's picture loader opens only those), and it is sized for the model (sharper and faster). A model that cannot see pictures hands a message with a photo to one that can, and the answer says which model wrote it.", "default": "admins"},
    {"id": "vryxcode_review", "title": "VryxCode: review like Cursor", "desc": "The VryxCode list grouped into Working, Ready for review and Done, each with the lines added and removed and its last line; reading, searching and thinking shown as quiet grey lines instead of cards; a chip for each changed file (path +52 -3) that opens the change; documents (PDF, Word, text) attached to a task for it to read first; and a short Done line with every file it changed.", "default": "admins"},
    {"id": "vryxcode_projects", "title": "VryxCode: projects organizer", "desc": "A new idea typed on the VryxCode home gets its own project, named from the idea (\"A bill splitter with tip\" becomes bill-splitter), unless you choose to build it in the current one; and the sessions list becomes an organizer like Claude's: every project with its sessions under it, newest first, numbered, a dot on the ones ready for review, and a + to start a new session in that project.", "default": "admins"},
    {"id": "model_bar", "title": "Message box in the model's colour", "desc": "The message box (its edge and glow) takes the colour of the model you picked (Flare orange, Equinox white, Solstice gold, Apogee ice blue), and lights up in that colour as the model is picked, with the colour wash in the same colour; everything else keeps the app's colours. On the website and in the Android app.", "default": "admins"},
    {"id": "vryxcode_fixes", "title": "VryxCode fixes (Oct 21)", "desc": "The overnight VryxCode fixes: pages that save things (a to-do list, a score) work in the preview instead of showing a storage error, a missing favicon or a blocked font is not reported as a problem, retries show as one line, edits that miss get the nearest real lines back, a step that keeps failing the same way is told to change approach, and stop messages that fit the model you are on.", "default": "admins"},
    {"id": "phone_alerts", "title": "Android: notifications", "desc": "The Android app tells you, with the phone's own notifications, when a VryxCode session finishes, needs you or stops, with a live 'working on it' notification while it runs (so it carries on when you switch apps), and when a chat answer is ready while the app is in the background. Tapping one opens that session or chat. The app asks for permission the first time.", "default": "admins"},
    {"id": "vryxcode_preview", "title": "VryxCode: preview follows the work", "desc": "The preview opens the web page VryxCode changed last (not always index.html) and refreshes after every change, the Done line gets a Preview button, and VryxCode is told the preview exists, so asked for a link it points to Preview instead of saying it cannot make links.", "default": "admins"},
    {"id": "vryxcode_guardrails", "title": "VryxCode: guardrails", "desc": "Keeps VryxCode from going in circles or making the code worse: it stops when a change undoes an earlier one (and puts back the last passing files), when the tests stop getting better, or after 5 fixes that did not work; while fixing, each change must get smaller and the existing tests cannot be edited; it asks instead of guessing when unsure. Reviews check the change against the request, grade problems Critical, Major or Nitpick, and end on Approved when nothing serious is wrong; Fix them sends only the serious ones back, each proved with a failing test first.", "default": "admins"},
    {"id": "vryxcode_servers", "title": "VryxCode: run servers", "desc": "VryxCode can start the server it built (Flask, FastAPI, Express...) and you use it in the Preview: it runs sealed in the isolated sandbox with no network, and each request is carried in and out by Docker itself, so nothing else can reach it. Links, forms and logins work inside the Preview; Logs shows what it printed and Stop ends it (it also stops after 30 minutes unused). Needs Docker on the Emvryx computer.", "default": "admins"},
    {"id": "vryxcode_autocheck", "title": "VryxCode: build check after every change", "desc": "Like the red underlines in an editor: after VryxCode changes code, the whole project is built (go vet, tsc, cargo check, dotnet build) and any error, even one in another file the change broke, goes straight back to it to fix; it cannot say it is finished while the project does not build.", "default": "admins"},
    {"id": "vryxcode_open_pc", "title": "VryxCode: nothing blocked on this computer (owner only)", "desc": "In the owner's own VryxCode sessions on This computer, nothing is blocked: any program or language, a real terminal (bash, or cmd on Windows), programs it builds, and installs with the internet. Other people always use the isolated sandbox. The risk: a mistake by the model (deleting the wrong folder) happens on the real computer.", "default": "admins"},
    {"id": "vryxcode_record", "title": "VryxCode: record my sessions for testing (owner only)", "desc": "The owner's own VryxCode sessions are saved whole (their messages and the model's full replies, next to the session history on this computer), so they can be replayed through newer VryxCode code to find bugs: python tools/export_sessions.py makes one zip to send. Other people's sessions are never recorded.", "default": "admins"},
    {"id": "vryxcode_lines", "title": "VryxCode: Claude Code-style feed", "desc": "The VryxCode feed reads like Claude Code: steps that only look or run fold into one quiet grey line (\"Read 3 files, ran 2 commands \u203a\", tap to open it), the model's words in between, file changes as chips with their + and - lines, a plain box for your messages instead of the purple bubble, and a small working line with moving dots and the time.", "default": "admins"},
    {"id": "vryxcode_restore", "title": "VryxCode: Restore on each message", "desc": "Each of your messages in a VryxCode session gets a Restore button: one tap (and a yes) puts the project's files back as they were just before that message, like Rewind but straight from the feed.", "default": "admins"},
    {"id": "vryxcode_secrets", "title": "VryxCode: secrets per project", "desc": "Each project can keep secrets (an API key, a password for a database) in Settings of the project. Programs VryxCode runs get them as environment variables, but the model never sees them: they are never put in its messages, and if a value shows up in a command's output it is replaced with [secret NAME]. Kept encrypted on the Emvryx computer.", "default": "admins"},
    {"id": "vryxcode_github", "title": "VryxCode: save to GitHub", "desc": "When a session is done, Save to GitHub puts the project in a GitHub repository of yours (through the connected GitHub): a new branch, one commit with a description written from the session, and a pull request you can merge. You confirm each step; nothing is pushed by itself.", "default": "admins"},
    {"id": "vryxcode_dbview", "title": "VryxCode: database viewer", "desc": "A SQLite database in the project (.db, .sqlite) opens in the Files panel as tables: every table, its columns and its first 200 rows, with a search box. Read-only: nothing is changed.", "default": "admins"},
    {"id": "vryxcode_publish", "title": "VryxCode: publish to a public link", "desc": "Publish puts a web project (HTML, CSS, JavaScript) on a free public link with GitHub Pages, through the connected GitHub. It says exactly what will be public and asks first; Unpublish takes it down. Servers (Flask, Express) cannot go on Pages: they need the cloud machine.", "default": "admins"},
    {"id": "vryxcode_autocontinue", "title": "VryxCode: auto continue", "desc": "When VryxCode uses all its steps before the task is finished, it carries on by itself (up to 5 more rounds per message) instead of stopping; your usage limits still apply. The end of every message says plainly whether it is done: \u2713 Done, or Not finished with why and a Continue button.", "default": "admins"},
    {"id": "vryxcode_taskbox", "title": "VryxCode: task list box", "desc": "VryxCode's to-do list as a box like Claude Code's: every step of the plan, a ticked circle when done, a filled circle on the one it is doing now and a dashed circle on the ones still to come.", "default": "admins"},
    {"id": "vryxcode_options", "title": "VryxCode: talks first, with choices", "desc": "When a message to VryxCode is open-ended (\"let's build something\", \"what should I code?\"), it talks first like Claude does: it asks what you would like and offers a few choices to tap (ideas for a new project, or what to do next in one that has files), or you write your own. A message that says what to build starts straight away, as before.", "default": "admins"},
    {"id": "chat_panel", "title": "Chat: side panel", "desc": "When an answer has a web page, code, a table or a long document, Open in panel shows it next to the chat: a web page runs live (sealed off from your account), code and documents can be copied or downloaded, and Ask for a change updates the panel in place. On a phone the panel covers the chat until it is closed.", "default": "admins"},
    {"id": "chat_versions", "title": "Chat: edit and keep both", "desc": "Editing an earlier message keeps the old question and its answers as version 1: \u2039 1/2 \u203a under the message flips between them.", "default": "admins"},
    {"id": "chat_lines", "title": "Chat: quiet lines and sources", "desc": "Looking things up and thinking show as quiet grey lines (\u201cSearched the web: 3 sources \u203a\u201d, \u201cThought 4s\u201d) instead of a plain note, and the sources an answer used sit under it as small chips that open the page.", "default": "admins"},
    {"id": "chat_followups", "title": "Chat: suggested follow-ups", "desc": "Two or three tap-to-send suggestions under each answer (\u201cMake it shorter\u201d, \u201cExplain step 1\u201d, \u201cHow do I run it?\u201d), worked out from the answer itself: they appear at once and use no model time.", "default": "admins"},
    {"id": "chat_projects", "title": "Chat: projects", "desc": "Folders of chats become projects, like Claude Projects: each one can have its own instructions (\u201cFor my bakery: friendly, short, UK spelling\u201d) and files, used in every chat in it. New chat in a project starts with its files attached.", "default": "admins"},
    {"id": "chat_commands", "title": "Chat: / and @ in the message box", "desc": "Type / for quick commands (/summarize, /translate, /shorter, /explain, /checklist, /email) and @ to point at one of your documents or at what Emvryx remembers about you.", "default": "admins"},
    {"id": "chat_steer", "title": "Chat: steer while it answers", "desc": "You can type while an answer is being written: sending stops it where it is and the model carries on with your new instruction (\u201cshorter please\u201d), seeing what it had written so far.", "default": "admins"},
    {"id": "search_all", "title": "Search everything", "desc": "One search box (the magnifier in the sidebar, or Ctrl+K / Cmd+K on a computer) that finds any chat, document or setting as you type.", "default": "admins"},
    {"id": "chat_taskbox", "title": "Chat: task box for long answers", "desc": "When an answer looks things up or thinks for a while, a small box shows its steps like Claude Code: read the question, look it up, think, write the answer, each ticked off as it happens.", "default": "admins"},
    {"id": "chat_voice", "title": "Chat: voice", "desc": "Hold the microphone to talk instead of typing (it uses your browser's own speech typing), and a Read aloud button on each answer (read by your phone or computer itself).", "default": "admins"},
    {"id": "chat_cite", "title": "Answers: numbered sources", "desc": "When an answer uses looked-up facts (Wikipedia, the web, your documents), each fact gets the number of its source, like [1], and the number is a link to that source, so you can check where it came from.", "default": "admins"},
    {"id": "chat_verify", "title": "Answers: checked against the sources", "desc": "After an answer that used sources, every figure in it (a number, a year, a percentage) is looked for in those sources; a sentence with a figure that is not in any of them is marked \u201cnot found in the sources\u201d, so a made-up number stands out. Plain code: instant, no extra model time.", "default": "admins"},
    {"id": "chat_calc", "title": "Answers: sums checked", "desc": "Sums written out in an answer (\u201c12 \u00d7 7 = 84\u201d, \u201c15% of 80 is 12\u201d) are worked out again with an exact calculator; a wrong result is replaced with the right one and the answer says what was corrected. (Questions that are sums were already answered by the calculator.)", "default": "admins"},
    {"id": "accuracy_score", "title": "Models: accuracy over time", "desc": "Admin > Models shows each model's score on the everyday question sheet every time the checks are run, with the change since the run before (up or down), so you can see whether an update made it smarter or worse.", "default": "admins"},
    {"id": "pwa_install", "title": "Installed app: Install button and updates", "desc": "An Install Emvryx button in the menu (on iPhone it says how: Share > Add to Home Screen), and after an update a small \u201cEmvryx was updated: Refresh\u201d note in the installed app.", "default": "admins"},
    {"id": "pwa_offline", "title": "Installed app: offline", "desc": "With no internet, or when the PC is off, Emvryx shows your last 20 chats (kept on this device, never the private ones) instead of an error, and you can write messages: they are sent by themselves as soon as Emvryx is back.", "default": "admins"},
    {"id": "pwa_push", "title": "Notifications in the browser and installed app", "desc": "Settings > Notifications on this device: when an answer or a VryxCode session is ready while Emvryx is closed, the phone or computer shows a notification (the browser's own push service). Only a short line is sent, never the chat.", "default": "admins"},
    {"id": "pwa_share", "title": "Installed app: share to Emvryx and shortcuts", "desc": "Share text or a link from another app to Emvryx (it starts a new chat with it), open PDF, Word, text and picture files with Emvryx on a computer, and long-press the app icon for New chat, VryxCode and Talk.", "default": "admins"},
    {"id": "admin_crashes", "title": "Admin: crashes and errors", "desc": "A Crashes page in Admin lists the errors in server.log (newest first, the same error counted once) with the lines around each one, for the owner only (an error can hold private text). Fix this opens VryxCode on your Emvryx project (imported from GitHub) with the error and the rule to prove it with a failing test first; the fix comes back as a pull request, never straight onto the running app.", "default": "admins"},
    {"id": "apk_link", "title": "Android: one-tap download link", "desc": "Settings shows a Get the Android app button with a fixed link (the android-latest release on GitHub), always the newest app, and a QR code to open it on a phone.", "default": "admins"},
    {"id": "android_vryxcode", "title": "Android: VryxCode like the website", "desc": "The Android app's VryxCode gets the website's newer parts: the Preview button and running apps (logs and stop), the Claude Code-style feed, the review verdict with its Fix button, and Restore on each message. Each part still follows its own VryxCode switch.", "default": "admins"},
    {"id": "cloud_guide", "title": "Cloud machine: step-by-step setup", "desc": "Admin > Cloud machine gets a guide for a free Oracle Cloud machine (the Always Free Arm machine): each step in plain words with a check that it worked, ending with the machine connected so VryxCode's terminal and servers can run there instead of on this PC.", "default": "admins"},
    {"id": "android_native", "title": "Android: the app's own Memory, Documents, Skills and Settings", "desc": "In the Android app, Memory, Documents, Skills and Settings open as the app's own screens instead of the website's pages inside it: they open at once, follow the app's look, and say clearly when Emvryx cannot be reached, with Try again. Skills start a chat in that skill. The rest of Settings is under More settings.", "default": "admins"},
    {"id": "android_offline_model", "title": "Android: answers with the PC off", "desc": "The Android app can download your small Flare model (about 2 GB, once, over Wi-Fi is best) and run it on the phone itself: when the PC is off or there is no signal, chats still get answers, written on the phone. It uses your custom instructions and what Emvryx remembers about you (copied to the phone while the PC is on). Phone answers do not search the web and stay on the phone.", "default": "admins"},
    {"id": "chat_research", "title": "Chat: Deep Research", "desc": "A Research button by the message box: the question is searched several ways on the web (each angle a report needs), the pages are read, and the answer is written as a report with sections and numbered sources, showing each search as it goes. Only the search words leave the PC. Not in private chats.", "default": "admins"},
    {"id": "chat_live_voice", "title": "Chat: talk with Emvryx", "desc": "A Talk button opens a full-screen voice conversation: you speak, Emvryx answers out loud, then listens again, hands-free, until you end it. It uses the browser's own speech typing and voice (Chrome sends your voice to Google to turn it into words; the answer is written on your PC).", "default": "admins"},
    {"id": "chat_schedule", "title": "Chat: scheduled tasks", "desc": "Scheduled tasks in the menu: a message Emvryx answers by itself at a set time (every day, on weekdays, on chosen days, or once), into a chat of its own, with a notification when it is ready (for example a news summary every morning). Up to 10 each; they count on the person's plan like any message.", "default": "admins"},
    {"id": "android_phone_vision", "title": "Android: looking at pictures with the PC off", "desc": "The Android app can also download the PC's picture model (about 3 GB more, once, over Wi-Fi is best; a phone with 6 GB of memory or more): with the PC off, a picture sent in a phone chat is looked at on the phone itself, not only its words read, and the phone's model answers from what it shows. It takes a little while on a phone. Nothing leaves the phone.", "default": "admins"},
    {"id": "vryxcode_side_list", "title": "VryxCode: sessions on the left", "desc": "On a wide screen the VryxCode home shows your sessions in a column on the left, next to \u201cWhat should we build?\u201d, so starting something new and finding an older session are both in view. On a phone the list stays underneath.", "default": "admins"},
    {"id": "vryxcode_owner_pc", "title": "VryxCode: This computer for admins", "desc": "When the PC runs everyone's VryxCode sessions in the isolated sandbox, admins can still pick This computer for their own sessions: it works in the project folder on the PC with the usual short list of allowed programs (not \u201cnothing blocked\u201d). Everyone else stays in the sandbox. Only admins ever get it, whatever the audience; set it to Owner to keep it to the owner account.", "default": "admins"},
    {"id": "vryxcode_downloads", "title": "VryxCode: download what it built", "desc": "When a VryxCode session finishes, what it built is ready to download under the Done line, like the files Claude makes for you: a Windows program (.exe), an Android app (.apk), a Linux or Mac program or a Java program, each with a Download button, and a website or the whole project as a zip.", "default": "admins"},
    {"id": "app_updates", "title": "Apps: a new version is ready", "desc": "The Android app (and the Windows app) tell you when a newer version has been built, as Claude's app does: \u201cA new version of Emvryx is ready\u201d with Update, which downloads it, and Later, which waits for the next one.", "default": "admins"},
    {"id": "android_text_menu", "title": "Android: Ask Emvryx from any app", "desc": "Select words in any app (a message, an email, a web page) and Ask Emvryx appears next to Copy: Emvryx opens a new chat with them in the message box.", "default": "admins"},
    {"id": "android_quick_launch", "title": "Android: quick ways in", "desc": "Long-press the Emvryx icon for New chat, Talk, VryxCode and Chats on this phone; a home-screen widget with the same; and Emvryx can be the phone's assistant (Settings > Apps > Default apps > Digital assistant), so holding the power or home button opens it.", "default": "admins"},
    {"id": "android_reply_inline", "title": "Android: reply from the notification", "desc": "When an answer is ready, type your next message in the notification itself, like replying to a text: it is sent and the answer arrives in the same notification.", "default": "admins"},
    {"id": "android_camera_scan", "title": "Android: camera and document scan", "desc": "Next to Choose a picture: Take a photo, and Scan a document, which finds the page, straightens it and crops it (Google's scanner, on the phone) before Emvryx reads it.", "default": "admins"},
    {"id": "android_background_sync", "title": "Android: sync in the background", "desc": "Chats and VryxCode drafts written on the phone with the PC off go to the PC by themselves as soon as it is back, even when the app is closed (checked about every 15 minutes, only with a connection).", "default": "admins"},
    {"id": "android_offline_talk", "title": "Android: talk with the PC off", "desc": "Talk works in the phone's own chats too: you speak, the model on the phone answers out loud, using the phone's own speech typing and voice, with no PC and, where the phone can, no internet.", "default": "admins"},
    {"id": "android_assistant", "title": "Android: Emvryx as the phone's assistant", "desc": "Make Emvryx the phone's assistant (Settings > Apps > Default apps > Digital assistant): hold the power or home button and a bar opens over any app, like Gemini or Bixby. Ask anything by voice or typing, tap Ask about this screen, or give a command: open an app, set a timer or an alarm, the torch, directions, search, play on YouTube, a number to call, the camera or a settings page.", "default": "admins"},
    {"id": "android_auto_offline", "title": "Android: get offline ready by itself", "desc": "A phone with the room fetches what it needs for answers with the PC off by itself: the small phone model and Google\u2019s offline speech. On Wi-Fi or mobile data, only a model the phone has the memory and free space for, asked once first (admins are not asked). Stop or Remove in Settings stops it for good. The download keeps going with the app closed, with a progress notification and a Stop button. Needs the offline model switch.", "default": "admins"},
    {"id": "vryxcode_archive", "title": "VryxCode: archive or delete any session", "desc": "Every VryxCode session in the list can be tucked away into an Archived list (kept, with its files and history, and brought back any time) or deleted for good: on the website, the PWA and the Android app. Archived sessions are not in the normal list.", "default": "admins"},
    {"id": "android_full_settings", "title": "Android: Settings opens the full list", "desc": "In the Android app, Settings opens the full Settings (search, General, Chat and lookups, Memory, Data controls, Connected apps, Security, Account, About) straight away, like the website, instead of the short list with a More settings button. The phone model\u2019s own card moves to the On this phone screen (the Model button).", "default": "admins"},
    {"id": "android_vryxcode_home", "title": "Android: VryxCode home like the website", "desc": "The VryxCode home in the Android app looks like the website\u2019s: What should we build? with the build box, Effort, \u201cBuilds in a new project\u201d, and the project starters to start from, with your sessions under it.", "default": "admins"},
    {"id": "design_2027", "title": "Design: the 2027 look", "desc": "A new look across the website, the installed app and the Android app: a floating frosted-glass message bar with tiny glowing model tags and a pulsing amethyst send ring, pure black with a slow ambient glow, dense VryxCode lists with monospace numbers and ghost buttons, tactile cards, the usage as a pill, the sidebar in two blocks, words that fade in as they arrive, speed telemetry under replies, a quiet code theme, card-to-page transitions and shimmering loaders. Shown to the owner and the admins first.", "default": "admins"},
    {"id": "send_feedback", "title": "Send feedback from the app", "desc": "A Send feedback button in Settings (About) on the website and in the Android app: a person says what went wrong, what confused them or what they would like, and it goes to the owner's Answer reports list next to the answer reports, tagged with the screen and the app it came from. At most 10 an hour per person. Meant for the first testers.", "default": "admins"},
    {"id": "model_code_test", "title": "Models: coding test from real sessions", "desc": "Admin > Models gets a Coding test: the recorded VryxCode sessions (only your own, recorded with the switch for it) are turned into tasks with checks, and each of your models is run on them, sealed, to show which one codes best. Only your own models are tested, and nothing from them is used for training.", "default": "admins"},
    {"id": "chat_import", "title": "Import chats from a file", "desc": "Settings > Data controls gets Import chats: pick a file and its chats are added to your list in an Imported folder. It reads Emvryx\u2019s own Download my data zip, a ChatGPT or Claude export, or one chat saved as text or Markdown. In the Android app the same button is in Settings. Nothing imported is used for training.", "default": "admins"},
    {"id": "study_cards", "title": "Flashcards you can practise", "desc": "A reply that holds flashcards (from the Flashcards tool in Teacher mode, or any list of Term: meaning lines) gets a Practise button: flip each card, say Got it or Not yet, and at the end practise just the ones you missed. Decks are kept under My flashcards with how many you know. Attach your own document to the chat first and the cards come from it. On the website and in the Android app.", "default": "admins"},
]
# FIXES: one dict per bug fix: "id" (short name, must be unique), "product" (None for the app, or a product id like "vryxcode") and "text" (the plain line shown
# under "Fixed" in What's new). The \u201c style escapes in the text are just curly quote marks written in a way that is safe in any file encoding.
# Bug fixes people would notice, in plain words. Each goes out with the next bug-fix release of its part (product None: Publish bug fixes in Previews;
# "vryxcode": Push bug fixes in Models > VryxCode) and shows under "Fixed" in What's new. Add one line here with every fix that ships.
FIXES = [
    {"id": "vx_send_now", "product": "vryxcode", "text": "In VryxCode, Enter on your keyboard sends (Shift+Enter makes a new line), and your message shows up the moment you send it instead of after a pause; if the send fails your words go back in the box. On the website and in the Android app."},
    {"id": "vx_git_commands", "product": "vryxcode", "text": "VryxCode no longer hands git commands back to you (\u201cplease run these in your terminal\u201d): a commit message with quotes in it is understood, and if it still tries to hand the work back it is told once how to use its git tool. You are still asked before it commits or pushes."},
    {"id": "web_lookup_speed", "product": None, "text": "Looking things up on the web is faster: the pages of a search are opened at the same time (a slow site can no longer hold up the rest), Wikipedia and the web are searched together, the searches of a Research report run together, and the same lookup asked twice in a moment is remembered."},
    {"id": "vx_answer_not_waiting", "product": "vryxcode", "text": "When you ask VryxCode a question (like \u201cwhy did it fail?\u201d) and it just explains, it no longer says \u201cNot finished yet: it is waiting for your answer\u201d or repeats the same three buttons; it offers new things to ask, and \u201cShow me what you changed\u201d opens the changes right away."},
    {"id": "d27_light_mode", "product": None, "text": "The new look (Design 2027) is readable in light mode: its cards, the sidebar, your message and the message bar were dark with dark text, and are now soft white with deeper violet. On the website and in the Android app."},
    {"id": "vx_live_flicker", "product": "vryxcode", "text": "VryxCode's working line (the E with its three dots) no longer blinks very fast while it works, and it says what it is running, like \u201cRunning python test.py\u2026\u201d with the seconds beside it."},
    {"id": "vx_false_done", "product": "vryxcode", "text": "VryxCode no longer says it fixed your code when it saved nothing: a command it wrote like run(\"python test.py\") now really runs, and a claim of finished work with no file saved is sent back once, then reported plainly (so Preview and the editor are never left empty with no explanation)."},
    {"id": "web_voice_mic", "product": None, "text": "Voice typing and live voice on the website can start: the page no longer blocks its own microphone before you can be asked."},
    {"id": "android_menu_names", "product": None, "text": "In the Android app's side menu, names like \u201cScheduled tasks\u201d stay on one line; the grey note beside them gives way instead of squeezing the name to a letter per line."},
    {"id": "pwa_menu_solid", "product": None, "text": "On a phone, the menu in the modern look is solid: the chat behind it no longer shows through its rows."},
    {"id": "vx_windows_full_path", "product": "vryxcode", "text": "On a Windows PC, a file VryxCode names by its full path (C:\\...\\your project\\index.html) is that file, instead of a copy in a new folder inside the project."},
    {"id": "android_black_panel", "product": None, "text": "In the Android app, Admin, Settings and the other pages no longer end on a black screen when Emvryx is slow to answer: they say so, with Try again."},
    {"id": "pwa_offline_scripts", "product": None, "text": "The installed app (Install / Add to Home screen) keeps every part of the page for offline use, and takes an update as soon as there is one."},
    {"id": "site_hidden_parts", "product": None, "text": "The Emvryx website no longer leaves parts of a page invisible on a slow phone or computer."},
    {"id": "vx_go_builds", "product": "vryxcode", "text": "Go projects build and run again (every Go command failed on a missing build folder)."},
    {"id": "vx_java_starts", "product": "vryxcode", "text": "Java programs start again (the memory limit stopped Java from opening)."},
    {"id": "vx_csharp_sandbox", "product": "vryxcode", "text": "C# programs run in the isolated sandbox."},
    {"id": "vx_missing_program", "product": "vryxcode", "text": "When a program is not installed, VryxCode says so plainly and what to do instead, instead of \u201cexit code 127\u201d."},
    {"id": "vx_built_program", "product": "vryxcode", "text": "Running a program VryxCode built now explains where it can run, instead of only \u201cnot allowed\u201d (Windows paths too)."},
    {"id": "vx_test_results", "product": "vryxcode", "text": "VryxCode reads test results in every language, so it knows when the tests really pass."},
    {"id": "vx_small_fix_refused", "product": "vryxcode", "text": "A small, good fix (a line added at the top of a file, or text added at the end) is no longer refused as too big."},
    {"id": "vx_keep_going", "product": "vryxcode", "text": "VryxCode stops when it says it is done or offers something, instead of being pushed to keep going."},
    {"id": "vx_new_session_jump", "product": "vryxcode", "text": "A session you start while VryxCode is still opening no longer jumps back to the home screen."},
    {"id": "vx_deleted_returns", "product": "vryxcode", "text": "A session you delete just as it finishes no longer comes back in the list."},
    {"id": "vx_old_list", "product": "vryxcode", "text": "The sessions list no longer shows an older list for a moment."},
    {"id": "vx_stop_clears", "product": "vryxcode", "text": "After you press Stop in VryxCode, the next session no longer says \u201cStopping\u201d with a Stop button that does nothing."},
    {"id": "long_line_freeze", "product": None, "text": "An answer or a pasted text with one very long line of spaces no longer freezes the page or the Android app for seconds."},
    {"id": "vx_java_room", "product": "vryxcode", "text": "Java programs in VryxCode no longer fail now and then with \u201cinsufficient memory for the Java Runtime Environment\u201d on a busy computer: they now start with plenty of room."},
    {"id": "blank_page_busy_pc", "product": None, "text": "Opening Emvryx while the PC is busy no longer leaves a blank page now and then: every part of the page waits its turn and arrives."},
]
# A set of every fix id, so the tests (and callers) can check quickly that an id exists.
FIX_IDS = {f["id"] for f in FIXES}

# Products that are released like a model: every unpublished feature of VryxCode is part of the next VryxCode version. Each feature still has its own switch
# (for testing on the owner and admins); "Push update" in Admin > Models sends all of the waiting ones to everyone at once as, say, VryxCode 1.4.
# A "product" is a group of features released together under one version number (here only VryxCode). Keyed by product id.
PRODUCTS = {"vryxcode": {"title": "VryxCode", "desc": "The coding agent. Its new features wait here and go out together as the next VryxCode version."}}
# Bug-fix switches: they go out with a fixes release, never with new features (the owner's rule: features and fixes are pushed separately).
FIX_FLAGS = {"chat_fixes", "photo_fixes", "vryxcode_fixes"}
# Fill in two fields on every flag when the file loads. setdefault only sets a key if it is not there already, so an entry can still choose its own value.
for _f in FLAGS:
    # Every flag whose id starts with "vryxcode_" belongs to the VryxCode product (released together as one version).
    if _f["id"].startswith("vryxcode_"):
        _f.setdefault("model", "vryxcode")
    # "fix" for the bug-fix switches, "feature" for everything else.
    _f.setdefault("kind", "fix" if _f["id"] in FIX_FLAGS else "feature")
# Look a flag up by its id in one step instead of searching the list every time.
BY_ID = {f["id"]: f for f in FLAGS}
# A regex (a text pattern) for a version like "3.5" or "1.4.2": one to three digits, a dot, one to three digits, and optionally another dot and digits.
# (?:...) groups without remembering, and the trailing ? makes that last part optional.
VERSION_RE = re.compile(r"\d{1,3}\.\d{1,3}(?:\.\d{1,3})?")
# Versions are counted in tenths: a features release adds 0.5 (3.0 -> 3.5), a fixes release adds 0.1 (3.1 -> 3.2, 3.9 -> 4.0), a major one goes to
# the next whole number. "minor" and "patch" are the older names (saved schedules, the Android app) for features and fixes.
# The release kinds the callers may ask for. Two are new names ("features", "fixes"); "minor" and "patch" are the older names still accepted.
KINDS = ("features", "fixes", "major", "minor", "patch")
# Maps every kind name to one of the two categories, so the code only has to think about "features" and "fixes" ("major" counts as features).
CATEGORY = {"features": "features", "minor": "features", "major": "features", "fixes": "fixes", "patch": "fixes"}


def tenths(version):
    """A version as tenths: "3.5" -> 35. An older number that tenths cannot say (1.4.2, 1.12) carries on from the next whole number, never backwards."""
    # Split "1.4.2" into [1, 4, 2] numbers.
    parts = [int(x) for x in str(version).split(".")]
    # Pad with zeros and keep only three, so "3.5" becomes major 3, minor 5, patch 0.
    major, minor, patch = (parts + [0, 0])[:3]
    # A plain "major.tenth" version is just major*10 + tenth (3.5 -> 35).
    if minor <= 9 and patch == 0:
        return major * 10 + minor
    # Anything else cannot be said in tenths: go to the next whole number so the version never moves backwards.
    return (major + 1) * 10


def step(version, kind):
    """The next version after [version] for a release of [kind]: features add 0.5, fixes add 0.1, major goes to the next whole number ("3.5" -> "4.0")."""
    t = tenths(version)
    # // is whole-number division. "major" rounds up to the next multiple of 10; otherwise add 5 tenths (features) or 1 tenth (fixes).
    t = (t // 10 + 1) * 10 if kind == "major" else t + (5 if CATEGORY[kind] == "features" else 1)
    # Turn the tenths back into text: 40 -> "4.0" (// is the whole part, % the remainder).
    return f"{t // 10}.{t % 10}"


def flag_kind(fid):
    """The kind of release one switch goes out in when it is published alone: "features" or "fixes"."""
    return "fixes" if BY_ID[fid]["kind"] == "fix" else "features"


class Flags:
    """The live state of all feature switches: who sees what, the schedules, the app version and the release history. It is kept in memory and saved to
    flags.json after each change. One instance is shared by the whole server, so every change takes self.lock first."""

    def __init__(self, path=None, clock=time.time):
        """[path]: where flags.json lives (None: keep everything in memory only, used by tests). [clock]: a function that returns "now" in seconds; tests pass a fake one."""
        # Remember the file path, make a lock (only one thread may change the data at a time) and keep the clock.
        self.path, self.lock, self.clock = path, threading.Lock(), clock
        # Start with empty state; anything found in the file below replaces these.
        self.data = {"audiences": {}, "changed": {}, "scheduled": {}, "version": "1.0", "releases": [], "products": {}, "fixed": []}
        if path and os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    got = json.load(f)
                # Copy over only the known keys, and only if they hold the right kind of value (a dict or list), so a damaged file cannot break the app.
                self.data.update({k: got[k] for k in ("audiences", "changed", "scheduled", "releases", "products", "fixed") if isinstance(got.get(k), (dict, list))})
                if isinstance(got.get("version"), str) and VERSION_RE.fullmatch(got["version"]):
                    self.data["version"] = got["version"]                 # an older 1.4.2 stays as it was until the next release moves it on
                for i, r in enumerate(self.data["releases"], 1):         # releases saved before they were numbered
                    r.setdefault("seq", i)
            except (OSError, ValueError):
                # An unreadable or broken file is ignored: we carry on with the defaults rather than refuse to start.
                pass

    def _save(self):
        """Write the data to flags.json (the caller already holds the lock). Does nothing when there is no file path."""
        if not self.path:
            return
        # Write to a temporary file first, then swap it in with os.replace. The swap is all-or-nothing, so a crash half way never leaves a broken flags.json.
        tmp = self.path + ".tmp"
        # 0o600 is a file permission: only the owner of the file may read or write it.
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2)
        os.replace(tmp, self.path)

    def audience(self, fid):
        """The audience ("off", "owner", "admins" or "everyone") a feature has right now. Unknown ids are "off". Also applies a schedule that has come due."""
        if fid not in BY_ID:
            return "off"
        self._run_schedule(fid)
        a = self.data["audiences"].get(fid)
        # A saved value that is not a real audience (old or damaged data) falls back to the feature's default.
        return a if a in AUDIENCES else BY_ID[fid]["default"]

    def on(self, fid, who):
        """True when this person (a dict with user, founder, admin) may see the feature."""
        a = self.audience(fid)
        if a == "everyone":
            return True
        # Nobody is allowed when it is off, and a visitor who is not signed in (no [who]) only ever gets "everyone" features.
        if a == "off" or not who:
            return False
        if a == "owner":
            return bool(who.get("founder") or who.get("granter"))
        # The only audience left is "admins".
        return bool(who.get("admin"))

    def mapping(self, who):
        """A dict {flag id: True/False} for one person: what the web page and the Android app use to show or hide each feature."""
        return {f["id"]: self.on(f["id"], who) for f in FLAGS}

    def listing(self):
        """Every flag with its current audience, when it last changed and any schedule: the list shown in Admin > Previews."""
        return [dict(f, audience=self.audience(f["id"]), changed=self.data["changed"].get(f["id"]), scheduled=self.data["scheduled"].get(f["id"])) for f in FLAGS]

    def set_audience(self, fid, audience, by=""):
        """The owner picks a new audience for one feature. [by] is who did it (kept in the history). Raises ValueError for an unknown feature or audience."""
        if fid not in BY_ID:
            raise ValueError("no such feature")
        if audience not in AUDIENCES:
            raise ValueError("choose " + ", ".join(AUDIENCES))
        with self.lock:
            self.data["scheduled"].pop(fid, None)                 # a change by hand replaces a pending schedule
            self._apply(fid, audience, by, self.clock())
            self._save()

    def _apply(self, fid, audience, by, at, kind=None, notes=""):
        """Set one feature's audience (caller holds the lock). Going live for everyone is a release: the version goes up and the release history gets a line."""
        # audience_raw (not audience) because audience() would check the schedule again and we are already inside that check.
        was = self.audience_raw(fid)
        self.data["audiences"][fid] = audience
        self.data["changed"][fid] = {"by": by, "at": at}
        if audience == "everyone" and was != "everyone":
            self._release([fid], by, at, kind or flag_kind(fid), notes)

    def audience_raw(self, fid):
        """Like audience() but without looking at schedules, so it is safe to call while a schedule is being applied."""
        a = self.data["audiences"].get(fid)
        return a if a in AUDIENCES else BY_ID[fid]["default"]

    def _release(self, fids, by, at, kind="features", notes=""):
        """One app release. A fixes release also carries the waiting fix notes (FIXES); a features release never does."""
        # Move the app version forward, then note which features went live in this release.
        self.data["version"] = step(self.data["version"], kind)
        items = [{"id": f, "title": BY_ID[f]["title"], "desc": BY_ID[f]["desc"]} for f in fids]
        self.data["releases"].append({"seq": self.next_seq(), "version": self.data["version"], "kind": CATEGORY[kind], "at": at, "by": by, "notes": notes, "items": items,
                                      "fixes": self._take_fixes(None) if CATEGORY[kind] == "fixes" else []})
        # Keep only the newest 200 releases so the file does not grow forever (del list[:-200] removes everything except the last 200).
        del self.data["releases"][:-200]

    def next_seq(self):
        """The number for the next release line: one more than the highest used so far (1 when there are none)."""
        return max((r.get("seq", 0) for r in self.data["releases"]), default=0) + 1

    def last_seq(self):
        """The number of the newest release line (0 when there are none). Clients compare it with what they last saw to know if something is new."""
        return max((r.get("seq", 0) for r in self.data["releases"]), default=0)

    def record_model_release(self, model_id, label, kind, by, notes="", desc=""):
        """A model going live ("model-new") or getting an update that keeps its version ("model-update"). It is listed with the releases but does not change the app's own version."""
        if kind not in ("model-new", "model-update"):
            raise ValueError("choose model-new or model-update")
        with self.lock:
            # Notes are cut to 500 characters so one long note cannot bloat the file.
            self.data["releases"].append({"seq": self.next_seq(), "version": self.data["version"], "kind": kind, "model": label, "at": self.clock(), "by": by, "notes": str(notes)[:500],
                                          "items": [{"id": model_id, "title": label, "desc": desc}]})
            del self.data["releases"][:-200]
            self._save()

    def pending_fixes(self, product=None):
        """The fixes that have not been in a release yet, for this part (None: the app, or a product id)."""
        # "fixed" holds the ids already shipped; a set makes the "is it in there" check fast.
        done = set(self.data["fixed"])
        return [f for f in FIXES if f["product"] == product and f["id"] not in done]

    def _take_fixes(self, product=None):
        """The waiting fixes of this part go in the release being made (caller holds the lock): their words, and they are marked as released."""
        got = self.pending_fixes(product)
        self.data["fixed"].extend(f["id"] for f in got)
        return [f["text"] for f in got]

    def product_version(self, pid):
        """The version of a product (like VryxCode) as text, "1.0" when it has never been released or the saved value looks wrong."""
        v = (self.data["products"].get(pid) or {}).get("version")
        return v if isinstance(v, str) and re.fullmatch(r"\d{1,3}\.\d{1,3}", v) else "1.0"

    @staticmethod
    def next_product_version(version, kind):
        """What a product's version would become for a release of [kind] (same rules as the app version)."""
        return step(version, kind)

    def products(self):
        """Admin > Models: each product with its version, the features waiting for its next version, the live ones and the ones switched off."""
        out = []
        for pid, p in PRODUCTS.items():
            feats = [f for f in FLAGS if f.get("model") == pid]
            v = self.product_version(pid)
            # pick(test, kind) lists this product's features whose audience passes [test] (a small function), optionally only of one kind. A lambda is a one-line function.
            pick = lambda test, kind=None: [{"id": f["id"], "title": f["title"], "desc": f["desc"], "audience": self.audience(f["id"])} for f in feats
                                            if test(self.audience(f["id"])) and (kind is None or f["kind"] == kind)]
            out.append({"id": pid, "title": p["title"], "desc": p["desc"], "version": v, "label": f"{p['title']} {v}",
                        "next": {k: self.next_product_version(v, k) for k in ("features", "fixes")},
                        "waiting": pick(lambda a: a not in ("everyone", "off"), "feature"), "waiting_fixes": pick(lambda a: a not in ("everyone", "off"), "fix"),
                        "live": pick(lambda a: a == "everyone"), "held": pick(lambda a: a == "off"),
                        "fixes": [f["text"] for f in self.pending_fixes(pid)]})
        return out

    def push_product(self, pid, by="", kind="features", notes=""):
        """The product's waiting new features (kind "features", +0.5) or its waiting fixes and fix notes ("fixes", +0.1) go live for everyone as its
        next version (a model update in the release history; the app's own version does not change). A switch that is Off is on hold and stays out.
        Returns the new label ("VryxCode 1.5")."""
        if pid not in PRODUCTS:
            raise ValueError("no such model")
        if kind not in KINDS:
            raise ValueError("choose features or fixes")
        title, cat = PRODUCTS[pid]["title"], CATEGORY[kind]
        # Fix releases pick the "fix" switches, feature releases pick the "feature" ones.
        want = "fix" if cat == "fixes" else "feature"
        ids = [f["id"] for f in FLAGS if f.get("model") == pid and f["kind"] == want and self.audience(f["id"]) not in ("everyone", "off")]
        # Nothing to publish: no switches waiting and (for a fixes release) no fix notes waiting either.
        if not ids and not (cat == "fixes" and self.pending_fixes(pid)):
            raise ValueError(f"no {title} {'fixes' if cat == 'fixes' else 'new features'} are waiting")
        with self.lock:
            v = self.next_product_version(self.product_version(pid), kind)
            now = self.clock()
            # Put every waiting switch live for everyone and drop any schedule it had.
            for f in ids:
                self.data["scheduled"].pop(f, None)
                self.data["audiences"][f] = "everyone"
                self.data["changed"][f] = {"by": by, "at": now}
            self.data["products"][pid] = {"version": v, "at": now, "by": by}
            label = f"{title} {v}"
            self.data["releases"].append({"seq": self.next_seq(), "version": self.data["version"], "kind": "model-update", "model": label, "product": pid, "at": now, "by": by,
                                          "notes": str(notes)[:500], "items": [{"id": f, "title": BY_ID[f]["title"], "desc": BY_ID[f]["desc"]} for f in ids],
                                          "release": cat, "fixes": self._take_fixes(pid) if cat == "fixes" else []})
            del self.data["releases"][:-200]
            self._save()
        return label

    @staticmethod
    def next_version(version, kind):
        """What publishing would make the version: 3.0 -> features 3.5, fixes 3.1, major 4.0."""
        return step(version, kind)

    def next_versions(self):
        """The versions the app would get from a features release and from a fixes release, for the Publish buttons."""
        return {k: step(self.data["version"], k) for k in ("features", "fixes")}

    def version(self):
        """The app's current version as text, e.g. "3.5"."""
        return self.data["version"]

    def releases(self):
        """The release history, newest first (a copy, so callers cannot change the saved list)."""
        return list(reversed(self.data["releases"]))

    def preview_ids(self):
        """The ids of every feature that is not yet live for everyone."""
        return [f["id"] for f in FLAGS if self.audience(f["id"]) != "everyone"]

    def publish_all(self, by="", kind="features", notes=""):
        """Every app switch of one kind still in preview goes live for everyone as ONE release: the new features ("features", +0.5), or the bug-fix
        switches with the waiting fix notes ("fixes", +0.1). Returns the ids that went live."""
        if kind not in KINDS:
            raise ValueError("choose features or fixes")
        want = "fix" if CATEGORY[kind] == "fixes" else "feature"
        # Switches that are in preview, not on hold ("off"), not part of a product (those go out with the product's own push) and of the wanted kind.
        ids = [f for f in self.preview_ids() if self.audience(f) != "off" and not BY_ID[f].get("model") and BY_ID[f]["kind"] == want]   # Off = on hold; a product's go with its own push
        if not ids and not (want == "fix" and self.pending_fixes(None)):
            raise ValueError("no " + ("fixes" if want == "fix" else "new features") + " are waiting to be published")
        with self.lock:
            for f in ids:
                self.data["scheduled"].pop(f, None)
                self.data["audiences"][f] = "everyone"
                self.data["changed"][f] = {"by": by, "at": self.clock()}
            self._release(ids, by, self.clock(), kind, str(notes)[:500])
            self._save()
        return ids

    # Scheduled publishing: at a chosen time a feature moves to a wider audience (normally Everyone) by itself. Nothing needs to run in the
    # background: the time is checked whenever the feature is asked about, so it goes live on the first look after the time has passed.
    def _run_schedule(self, fid):
        """If this feature has a schedule whose time has passed, carry it out now and return it; otherwise return None."""
        due = self.data["scheduled"].get(fid)
        if due and self.clock() >= due["at"]:
            with self.lock:
                del self.data["scheduled"][fid]
                self._apply(fid, due["audience"], "schedule (set by %s)" % due.get("by", "?"), due["at"], due.get("kind") or None, due.get("notes", ""))
                self._save()
            return due
        return None

    def publish_now(self, fid, by="", kind=None, notes=""):
        """One switch to everyone now; [kind] None: as what it is (a feature +0.5, a fix +0.1)."""
        if fid not in BY_ID:
            raise ValueError("no such feature")
        kind = kind or flag_kind(fid)
        if kind not in KINDS:
            raise ValueError("choose features or fixes")
        with self.lock:
            self.data["scheduled"].pop(fid, None)
            # Only make a release if it was not already live; publishing twice must not bump the version twice.
            if self.audience_raw(fid) != "everyone":
                self.data["audiences"][fid] = "everyone"
                self.data["changed"][fid] = {"by": by, "at": self.clock()}
                self._release([fid], by, self.clock(), kind, str(notes)[:500])
            self._save()

    def schedule(self, fid, at, audience="everyone", by="", kind=None, notes=""):
        """Plan a feature to move to [audience] at time [at] (seconds since 1970, the usual computer clock). Raises ValueError for a bad id, kind, audience or time
        (the time must be in the future and within a year)."""
        if fid not in BY_ID:
            raise ValueError("no such feature")
        kind = kind or flag_kind(fid)
        if kind not in KINDS:
            raise ValueError("choose features or fixes")
        if audience not in AUDIENCES:
            raise ValueError("choose " + ", ".join(AUDIENCES))
        # The time may arrive as text from a web form; turn it into a number or complain in plain words.
        try:
            at = float(at)
        except (TypeError, ValueError):
            raise ValueError("choose a date and time")
        now = self.clock()
        if at <= now:
            raise ValueError("choose a time in the future")
        # 86400 is the number of seconds in a day, so this is "more than a year ahead".
        if at > now + 366 * 86400:
            raise ValueError("choose a time within the next year")
        with self.lock:
            self.data["scheduled"][fid] = {"at": at, "audience": audience, "by": by, "kind": kind, "notes": str(notes)[:500]}
            self._save()

    def cancel_schedule(self, fid):
        """Remove a planned change for this feature (does nothing if there was none)."""
        with self.lock:
            if self.data["scheduled"].pop(fid, None) is not None:
                self._save()
