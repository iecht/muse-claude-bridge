English | [简体中文](bridge-vs-plugin.zh-CN.md)

# Browser plugin vs. bridge: one measured example

Muse can also drive a browser through its own plugin, installed directly in the browser. That works. For tasks that need the exact text of a page, the bridge's fixed actions, which read the page's own data, have so far been more reliable.

## What was compared

One run on 25 December 2026: read the full text of the first 10 saved notes on Xiaohongshu, same account, both ways. The figures and the comparison were reported by Muse; they are one sample, not a benchmark.

| | Plugin in the browser | Bridge fixed actions |
|---|---|---|
| Time | about 2 minutes, 28 steps | about 90 seconds of execution |
| Text | 3 of 10 notes clearly differed from the original | raw text field from the page's data |
| Tabs | opened in the user's own space | a separate space |

The bridge's time excludes the model's thinking between calls. Putting all 10 notes into one call timed out, so it took two batches.

## Example

The note titled "小红书冷知识 ①" (by 早睡早起) lists four observations. Paraphrased from the text read through the bridge:

1. Shared links effectively reveal who you are.
2. Original image addresses on the web version are not encrypted.
3. Photo EXIF data is poorly cleaned, so camera and editing details can leak.
4. The web video stream is AI-enhanced, sharper but not what the creator intended.

The first one begins with the words "分享链接形同实名".

The plugin run instead returned points that are not in the note, such as "收藏夹是第二大脑" (your saved list is a second brain) and a claim that informative titles get 30% more views.

In another of the three, the original was about 1,000 characters of features and setup steps, and the plugin run returned a few lines of slogans.

## What to take from it

- Speed was not the main difference. Most time goes into model round trips; the bridge can send up to 20 steps at once, but one badly sized call can time out and be wasted.
- Accuracy and isolation were the difference.
- The differences in the plugin's text were observed. **The cause (truncation, summarizing or filling in) has not been established.** Another version or another site may behave differently.

The Xiaohongshu actions themselves are not part of this repository. See [adding restricted actions for one website](site-actions.md).
