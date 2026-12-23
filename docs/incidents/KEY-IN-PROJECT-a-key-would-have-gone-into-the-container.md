# KEY-IN-PROJECT: a key would have gone into the container

**Report ID:** KEY-IN-PROJECT · **Date:** 2026-12-23 · **Status:** fixed before use
**Found:** by us, when we looked at the project's folder shortly before the first build with a paid model.

## Problem

The owner had put the API key into a text file in the project's folder. `facilitator start` copies the whole folder into the container. The agent could have read the key there, and could have sent it to the model
as a part of its work. All of our work on keeping the key outside would have been for nothing. No build had started, so nothing was copied.

## Root cause

- We had a search for secrets, but only for making a copy from Git. The start command copies a folder in another way, and nobody had connected the two.
- Our test looked for the key in the container, but with a project that held none. It showed that **we** do not put it there, and not that nobody does.

## Fix

Before the first copy, the start command searches every file that would be copied. If one looks like a key or another secret, nothing is copied or asked. It names the file and the kind of secret, and never the content. It looks
twice: before the first question, and again just before copying. This holds for every build, also with a model on this machine.

## Verification

Tests put made-up secrets into a project: in a text file, in code, in a file of settings, in one that Git ignores, and in one that is saved with two bytes for each letter. Each time nothing is copied. Another test adds the file while
the owner would be answering.

## Lesson

**Ask how a secret could get in by any way, and not only by ours.** A search knows only certain kinds, so it is a second line and not a promise.
