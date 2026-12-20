# Search local exports by voice

Say **“Hey Kim, search local files, mail and messages for Atlas launch.”** KIM names the selected folders and asks for confirmation before listing or reading exports. Say **“yes”** to search once, or **“cancel”** to leave them unread. Use **“search local messages for Atlas”** to limit a request to one source.

## Choose the sources

Place only material you have permission to search in the folders below. Use local folders under your Windows home directory. Only the folders named in the request must exist. KIM does not create them, connect to an account or monitor them in the background.

| Source | Folder under the user profile | What matches |
|---|---|---|
| Files | `Documents/KIM Search/Files` | A filename stem or one line in a UTF-8 text or Markdown file (`.txt`, `.md`) |
| Mail | `Documents/KIM Search/Mail` | One decoded subject in an exported `.eml` message. The file is read into memory. Body and attachments are excluded from matching. |
| Messages | `Documents/KIM Search/Messages` | One line in a UTF-8 `.txt` chat export |

All search words must occur within the same matching field or line, in any order. Matching ignores case. KIM reports counts and up to three filenames and locations per source in alphabetical order. It does not recite matching text. Search results cannot be opened by file number. A new search clears any previous numbered file selection.

## Limits and privacy

- Use at most 50 directory entries per selected folder, including unsupported entries. KIM stops if the limit is exceeded. It never searches inside child directories.
- Supported exports must be at most 64 KiB. Text files must have at most 500 lines. Hidden files, links, unsafe paths, detected secrets and unreadable content are excluded. The existing secret filters cannot identify every sensitive value. Filenames may be spoken aloud.
- Only selected folder identities are checked before approval. The search uses the contents present at execution. A replaced or unavailable folder requires a new request. Remove exports from the selected folders to exclude them from subsequent searches.
- The command uses the local file permission and the existing voice approval flow. It does not invoke a model or build a persistent search index. The voice interface can display the request and results. The action log omits query text, filenames and matched content.

This covers a bounded part of F16. Live mailbox and messaging connectors, activity search, broader document formats, persistent source preferences and indexing remain open. Physical Windows voice acceptance requires a separate device run.
