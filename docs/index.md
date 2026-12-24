# QueueGlass documentation

QueueGlass is a live analytics dashboard for a user's Slurm jobs. A background
collector pulls accounting data (`sacct`) and the live queue (`squeue`) over
SSH; a NiceGUI web app renders KPIs and configurable charts from the cached
data.

The documentation follows [Diátaxis](https://diataxis.fr): four kinds of pages,
each answering a different question.

| Section | Question it answers | Start here |
| --- | --- | --- |
| [Tutorials](tutorials/index.md) | "I am new; teach me by doing" | [Getting started](tutorials/getting-started.md) |
| [How-to guides](how-to/index.md) | "I need to get a task done" | [Authenticate over SSH](how-to/authenticate-ssh.md) |
| [Reference](reference/index.md) | "What exactly are the flags, fields and files?" | [CLI reference](reference/cli.md) |
| [Explanation](explanation/index.md) | "Why is it built this way?" | [Architecture](explanation/architecture.md) |

If you just want to see it running, go to
[Tutorial 1: Getting started](tutorials/getting-started.md).
