---
version: alpha
name: "Agri Radar / Quiet Research"
description: "Reading-first research intelligence, not a SaaS dashboard."
colors:
  primary: "#18322B"
  secondary: "#5F746B"
  tertiary: "#176B4D"
  neutral: "#F5F7F4"
  surface: "#FFFFFF"
  line: "#DDE6E0"
  alert: "#A54838"
typography:
  h1:
    fontFamily: "system-ui, 'PingFang SC', 'Microsoft YaHei', sans-serif"
    fontSize: 1.6rem
    fontWeight: 700
    lineHeight: 1.3
  body-md:
    fontFamily: "system-ui, 'PingFang SC', 'Microsoft YaHei', sans-serif"
    fontSize: 1rem
    lineHeight: 1.8
rounded:
  sm: 4px
  md: 8px
spacing:
  sm: 8px
  md: 16px
  lg: 32px
components:
  button-primary:
    backgroundColor: "{colors.tertiary}"
    textColor: "{colors.surface}"
    rounded: "{rounded.sm}"
    padding: 12px
  button-primary-hover:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.surface}"
    rounded: "{rounded.sm}"
    padding: 12px
  surface-card:
    backgroundColor: "{colors.neutral}"
    textColor: "{colors.primary}"
    rounded: "{rounded.sm}"
    padding: 24px
  status-error:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.alert}"
    rounded: "{rounded.sm}"
    padding: 12px
---

## Overview

Agri Radar is a quiet, evidence-first intelligence reader. Daily briefs favour reading; the radar workspace favours investigation. No stock images, decorative charts, gradients, emoji or fake urgency.

## Colors

Ink green for text, forest green for selected states and links. Warm red only for source failures. Selection does not imply truth or severity.

## Typography

System Chinese-compatible sans for reliable static loading. Body copy line height 1.8. Labels are 14px or larger on phone; no metadata below 12px. Numbers use tabular figures.

## Layout

880px reading width; 1320px maximum workspace width. On phone, content stays in one column. Filters have 44px hit targets and 16px text. Evidence and scoring sit behind keyboard-accessible details.

## Components

Use borders and spacing instead of shadows. Use text on every icon. Loading, empty, error and stale states are explicit. Source error is not proof of no news; a future issue date is not a new news date.

## Do's and Don'ts

- DO preserve source text and original links.
- DO share filter and mode state through URLs.
- DO distinguish candidate events from the selected-event archive and merged timeline.
- DON'T promote multi-source coverage as independently verified.
- DON'T add meaningless numbers or visual effects.
