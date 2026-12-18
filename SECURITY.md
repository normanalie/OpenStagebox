# Security

## Report a problem

Open a public [issue on GitHub](https://github.com/normanalie/OpenStagebox/issues/new), for a vulnerability as for
any other problem, and for private or manufacturer data found in this repository. There is no private channel.

## What to know

- SoundGrid has no authentication. Anyone on the network can control gain and 48 V. **Use a dedicated network.**
- The stagebox accepts unsigned firmware over USB in its update mode. That is how OpenStagebox is installed, and it
  means that physical access is full access. The firmware refuses updates sent over the network.
- The Manager checks SHA-256 values of its embedded files. They detect damage; they do not prove who made a file.
  Releases are not signed yet: compare the SHA-256 with the published one.
- The Manager works offline and sends no data.
