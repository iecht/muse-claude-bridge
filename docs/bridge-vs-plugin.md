English | [简体中文](bridge-vs-plugin.zh-CN.md)

# Browser plugin vs. bridge: one measured example

Muse can also drive a browser through its own plugin, installed directly in the browser. That works. For tasks that need the exact text of a page, the bridge's fixed actions, which read the page's own data, have so far been more reliable.

## What was compared

One run on 25 December 2026: read the full text of 10 posts on one content site, same account, both ways. The figures and the comparison were reported by Muse; they are one sample, not a benchmark.

| | Plugin in the browser | Bridge fixed actions |
|---|---|---|
| Time | about 2 minutes, 28 steps | about 90 seconds of execution |
| Text | 3 of 10 posts clearly differed from the original | raw text field from the page's data |
| Tabs | opened in the user's own space | a separate space |

The bridge's time excludes the model's thinking between calls. Putting all 10 posts into one call timed out, so it took two batches.

## Example

In one of the three, the post listed four observations. The bridge returned them as written. The plugin run returned points that are not in the post.

In another, the original was about 1,000 characters of features and setup steps, and the plugin run returned a few lines of slogans.

## What to take from it

- Speed was not the main difference. Most time goes into model round trips; the bridge can send up to 20 steps at once, but one badly sized call can time out and be wasted.
- Accuracy and isolation were the difference.
- The differences in the plugin's text were observed. **The cause (truncation, summarizing or filling in) has not been established.** Another version or another site may behave differently.

The site-specific actions used here are not part of this repository. See [adding restricted actions for one website](site-actions.md).
