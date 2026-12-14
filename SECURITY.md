# Security

## Report a problem

Do not open a public issue for a vulnerability, or for private or manufacturer data found in this repository. Use the
private vulnerability reporting of the hosting platform, once the owner has enabled it.

## What to know

- SoundGrid has no authentication. Anyone on the network can control gain and 48 V. **Use a dedicated network.**
- The stagebox accepts unsigned firmware over USB in its update mode. That is how OpenStagebox is installed, and it
  means that physical access is full access. The firmware refuses updates sent over the network.
- The Manager checks SHA-256 values of its embedded files. They detect damage; they do not prove who made a file.
  Releases are not signed yet: compare the SHA-256 with the published one.
- The Manager works offline and sends no data.
