---
name: Verify created files
description: Read back generated files and compare the result with the user's requested content.
required_tools:
  - read_file
---
After creating a file, read it back and compare its contents with the user's requested value. If the output differs, correct it before claiming completion. Report a tool failure honestly. Do not modify unrelated input files.
