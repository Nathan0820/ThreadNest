---
name: Threadnest
description: A quiet members-only notebook for short posts, opened from a lakeside view.
colors:
  ink-black: "#171717"
  paper: "#fafafa"
  card-white: "#ffffff"
  body-graphite: "#3e3e3e"
  soft-graphite: "#555555"
  muted-graphite: "#707070"
  input-edge: "#909090"
  hairline: "#e9e9e9"
  selected-fill: "#ededed"
  soft-fill: "#f1f1f1"
  subtle-fill: "#f6f6f6"
  error-red: "#a62525"
  error-wash: "#fbf1f1"
  lake-ink: "#163d39"
  lake-teal: "#287269"
  morning-sky: "#e0f1f0"
  mist-cream: "#fff6df"
  sunrise: "#ffac70"
  far-ridge: "#c4d5c2"
  mid-ridge: "#88b2a5"
  near-ridge: "#518c84"
  pine: "#225f5b"
  shore: "#103f40"
  water: "#64a9a6"
typography:
  display:
    fontFamily: "Georgia, Times New Roman, serif"
    fontSize: "clamp(68px, 7.45vw, 122px)"
    fontWeight: 500
    lineHeight: 0.96
    letterSpacing: "-0.063em"
  headline:
    fontFamily: "Georgia, Times New Roman, serif"
    fontSize: "clamp(38px, 4.3vw, 68px)"
    fontWeight: 500
    lineHeight: 1.06
    letterSpacing: "-0.05em"
  auth-title:
    fontFamily: "Manrope Variable, sans-serif"
    fontSize: "29px"
    fontWeight: 800
    lineHeight: 1.3
    letterSpacing: "-1.1px"
  page-title:
    fontFamily: "Manrope Variable, sans-serif"
    fontSize: "21px"
    fontWeight: 800
    lineHeight: 1.35
    letterSpacing: "-0.65px"
  post-title:
    fontFamily: "Manrope Variable, sans-serif"
    fontSize: "16px"
    fontWeight: 750
    lineHeight: 1.5
    letterSpacing: "-0.12px"
  body:
    fontFamily: "Manrope Variable, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.8
  ui:
    fontFamily: "Manrope Variable, sans-serif"
    fontSize: "14px"
    fontWeight: 600
  label:
    fontFamily: "Manrope Variable, sans-serif"
    fontSize: "11px"
    fontWeight: 500
rounded:
  sm: "0.4rem"
  md: "0.55rem"
  lg: "0.75rem"
  xl: "1rem"
  2xl: "1.25rem"
  control: "9px"
  nav: "12px"
  note: "16px"
  panel: "20px"
  pill: "40px"
spacing:
  panel-x: "28px"
  panel-x-mobile: "21px"
  gutter: "36px"
  stack: "20px"
components:
  button-primary:
    backgroundColor: "{colors.ink-black}"
    textColor: "{colors.card-white}"
    rounded: "{rounded.nav}"
    height: "46px"
  button-outline:
    backgroundColor: "{colors.card-white}"
    textColor: "{colors.ink-black}"
    rounded: "{rounded.control}"
    height: "33px"
  button-ghost-hover:
    backgroundColor: "{colors.subtle-fill}"
    textColor: "{colors.ink-black}"
  landing-join:
    backgroundColor: "{colors.lake-ink}"
    textColor: "{colors.morning-sky}"
    rounded: "{rounded.pill}"
    padding: "16px 26px"
  nav-link:
    textColor: "{colors.muted-graphite}"
    typography: "{typography.ui}"
    rounded: "{rounded.nav}"
    height: "50px"
    padding: "0 16px"
  nav-link-active:
    backgroundColor: "{colors.selected-fill}"
    textColor: "{colors.ink-black}"
  input:
    backgroundColor: "{colors.card-white}"
    textColor: "{colors.ink-black}"
    rounded: "{rounded.lg}"
    height: "43px"
    padding: "10px 13px"
  post-card:
    backgroundColor: "{colors.card-white}"
    textColor: "{colors.body-graphite}"
    typography: "{typography.body}"
    padding: "25px 28px 19px"
  main-panel:
    backgroundColor: "{colors.card-white}"
    rounded: "{rounded.panel}"
  sidebar-note:
    backgroundColor: "{colors.card-white}"
    rounded: "{rounded.note}"
    padding: "23px 20px 21px"
  draft-badge:
    backgroundColor: "{colors.soft-fill}"
    textColor: "{colors.ink-black}"
    typography: "{typography.label}"
    rounded: "5px"
    padding: "2px 6px"
---

# Design System: Threadnest

> **App screens have moved on.** For the signed-in app and the sign-in pages, follow `docs/design/` ("The Reading Desk": lake-tinted tokens, Georgia page titles, screens through Sprint 7). Where it disagrees with the app sections below, `docs/design/` wins. The landing-page sections here still apply.

## Overview

**Creative North Star: "The Lakeside Notebook"**

Threadnest is two places that belong together: a view and a notebook. The landing page is the view. It's a layered lakeside landscape with ridges, pines, birds, a rising sun (a moon at night) and a serif headline, and it tells a visitor what kind of place this is before they read a word. The app is the notebook you carry inside: plain paper, graphite ink, hairline rules and nothing competing with what people wrote.

The notebook stays quiet on purpose. Members come for a short thought from someone they know, so the chrome is monochrome, flat and predictable, and the only things with weight are the author's name, the post title and the words. Colour and illustration are spent where a visitor decides whether to join. Inside the app, hierarchy comes from weight and spacing, never from decoration.

Both places follow the light. Light mode is a morning window seat and dark mode is midnight on the same lake. Each browser remembers the choice made with one switch.

**Key Characteristics:**
- Monochrome app surfaces (graphite on paper) with tonal layering instead of shadows.
- A single illustrated world, the lakeside landscape, used on the landing page.
- Serif display type (Georgia) only in the landing page's big moments. Manrope everywhere else.
- Every visibility state is labelled in words: Only you, Members.
- Gentle, rounded geometry: 9–12px controls, 16–20px panels, pill CTAs on the landing page.
- Motion settles in (exponential ease-out) and is fully disabled under reduced motion. On the landing hero, headlines and prompts are inked in left to right, and the clouds, birds and lake ripples drift on slow loops that pause off screen. Changing the theme spreads the new one in a circle from the switch (ease-in-out, 750ms).

## Colors

The app uses graphite on paper with no hue. The landing page uses a cool lakeside palette of teal ink, morning sky and a warm sunrise. Both have night versions.

### Primary
- **Ink Black** (#171717; dark: #f5f5f5): primary text, primary buttons, active tab underline, focus outline.
- **Lake Ink** (#163d39; dark: #eefafa): landing text and the landing's pill "Join" buttons.
- **Lake Teal** (#287269; dark: #ace5da): the italic second line of landing headlines ("*Big connections.*"), and nowhere else.

### Neutral
- **Paper** (#fafafa; dark: #101011): page background behind the panels.
- **Card White** (#ffffff; dark: #19191b): main panel, sidebar note, dialogs, landing writing card.
- **Body Graphite** (#3e3e3e; dark: #dbdbdf): post body text.
- **Soft Graphite** (#555555; dark: #c5c5ca): secondary UI text and the appearance switch label.
- **Muted Graphite** (#707070; dark: #ababaf): timestamps, descriptions, inactive nav, meta rows.
- **Input Edge** (#909090; dark: #76767b): form field borders.
- **Hairline** (#e9e9e9; dark: #363639): every divider and panel border.
- **Selected / Soft / Subtle Fill** (#ededed / #f1f1f1 / #f6f6f6; dark: #333337 / #29292d / #212124): active nav, hover and badge fills, and the feed divider band.
- **Error Red / Error Wash** (#a62525 / #fbf1f1; dark: #ff9696 / #3d2226): destructive text and the error-state icon well.

### Tertiary (landing landscape only)
- **Morning Sky → Mist Cream** (#e0f1f0 → #fff6df; dark: #101f38 → #516781): the vista's vertical gradient and the light section bands.
- **Sunrise** (#ffac70; dark moon: #ffefc1): the sun disc.
- **Far / Mid / Near Ridge** (#c4d5c2, #88b2a5, #518c84): mountain layers, from back to front.
- **Pine / Shore / Water** (#225f5b, #103f40, #64a9a6): tree lines, the shoreline and the closing invitation band, and the lake gradient.

**The Paper Stays Grey Rule.** Inside the signed-in app, no hue appears except Error Red. If a screen needs emphasis, use weight, size or a fill step, not a colour.

**The Landscape Owns the Palette Rule.** Lakeside colours are scoped to `.welcome` (the landing page). Using them in the app is a deliberate design change, not a polish detail.

## Typography

**Display Font:** Georgia (with Times New Roman and serif as fallbacks). Classic, bookish and a little literary, used only for the landing page's big statements.
**Body Font:** Manrope Variable (self-hosted via `@fontsource-variable/manrope`). A warm, rounded grotesque for everything people read and tap.

### Hierarchy
- **Display** (Georgia 500, clamp(68px, 7.45vw, 122px), line-height 0.96, -0.063em): the landing hero, two stacked lines with the second in italic Lake Teal.
- **Headline** (Georgia 500, clamp(38px, 4.3vw, 68px), 1.06, -0.05em, balanced): landing section headings (tour, statement, feed, controls, themes, FAQ, invitation).
- **Auth Title** (Manrope 800, 29px, 1.3, -1.1px): sign-in and register headings.
- **Page Title** (Manrope 800, 21px, 1.35, -0.65px): feed headers (Home, Your posts, Drafts) and sidebar headings at 22px.
- **Post Title** (Manrope 750, 16px, 1.5): post titles in lists. Detail view uses 21px.
- **Body** (Manrope 400, 15px, 1.8): post content, with `pre-wrap` and `overflow-wrap: anywhere`.
- **UI** (Manrope 600, 14px): navigation and controls. The body base is 14px.
- **Label** (Manrope 500–750, 11px): timestamps, meta rows, badges and footers. Nothing in the app goes below 11px.

**The Eleven-Pixel Floor Rule.** No text in the app is smaller than 11px.

## Layout

The desktop layout has three columns (`194px | minmax(0, 640px) | 228px`) with a 36px gutter, a 1170px maximum width and 28px top padding. The left rail is sticky and holds the brand, nav, New post, appearance switch and account. The centre column is one rounded panel containing the page. The right rail is a sticky invitation note plus the "Less noise. More conversation." wordmark.

- **≥1500px:** the grid widens.
- **≤1150px:** the left rail collapses to an icon rail and labels are hidden.
- **641–820px:** tablet adjustments.
- **≤640px:** single column. The panel loses its border and radius and becomes the page. The mobile header shows the brand, theme button and avatar, and a fixed bottom nav (64px plus safe area) has a raised New post button in the middle.
- **Inside the panel:** 28px horizontal padding (21px on mobile). Feed headers are 100px tall. Posts are separated by hairlines, not gaps.
- **Landing page:** full-bleed bands with 5–6% side padding and a 1240px header, with `clamp(56px, 8vw, 114px)` between sections. Breakpoints are 850, 760, 600 and 365px.

## Elevation & Depth

The app is flat and tonal. Depth comes from the paper → card step, hairline borders and the fills, not from shadows. The main panel carries a near-invisible ambient shadow (`0 5px 28px #00000002`) only to keep its edge from looking cut out.

**Shadow Vocabulary:**
- `0 16px 44px #102e3530, 0 2px 5px #102e3512`: the landing writing card, which floats over the lake.
- `0 12px 28px #103f4020, -10px 8px var(--sky), -18px 16px var(--mist)`: the tour's stacked "paper" card, the only layered offset.
- `0 1px 2px rgb(0 0 0 / 0.2)`: the appearance switch knob.
- Dialogs and menus use the shadcn/Radix defaults.

**The Things That Float Rule.** Only things that genuinely float (dialogs, menus, the landing writing card, the switch knob) get a real shadow. Cards and panels that sit on the page never do.

## Shapes

Corners are soft but not bubbly. The radius grows with the element's size: 5px badges, 9px compact buttons, 10px auth submit, 12px nav items and rail compose, 16px sidebar note, 20px main panel, 50% avatars, and 40px pills for landing CTAs. The shadcn base scale (`--radius` 0.75rem; sm 0.4rem to 2xl 1.25rem) backs the components. The tour illustration is arch-topped (`50% 50% 18px 18px`), the one ornamental shape. Borders are always 1px hairlines. Active tabs use a 2px bottom border in Ink Black.

## Components

### Buttons
Calm and solid, with labels that name the action.
- **Primary:** Ink Black fill, white text, 12px radius, 46px tall in the rail (44px auth submit, 10px radius). Hover fades to 80%. Active nudges down 1px. Disabled sits at 50% opacity.
- **Outline:** a card-coloured fill with a hairline border and a 9px radius, 33–37px tall, for secondary actions (Post, Try again, Write a post).
- **Ghost / icon:** no fill until hover (Subtle Fill). Used for refresh, post menu, copy link and sign out.
- **Landing pill ("Join"):** Lake Ink fill, Morning Sky text, 40px radius, 16×26px padding. Hover lifts 2px and the arrow slides 3px. Active scales to 0.97.

### Navigation
- **Rail link:** 50px tall, 12px radius, 15px icon gap, Muted Graphite. Hover adds the Soft Fill. Active adds the Selected Fill, Ink Black text at weight 750, and the icon stroke goes from 1.7 to 2.2.
- **Personal tabs** (Published / Drafts): text tabs with a 2px Ink Black underline when selected. "Only you" sits beside Drafts as a small grey chip.
- **Mobile bottom nav:** five 52×43 targets. The middle one is an Ink Black New post button.

### Post card (signature)
The heart of the notebook: an avatar on the left, and on the right the byline (name weight 750, time in Muted Graphite), the title, the body and a meta row ("Members" or "Only you can see this" with an icon on the left; View post and Copy link on the right). Hairline-separated, with no fill or shadow. The owner's menu is a ghost icon pinned top-right. Drafts get a grey "Draft" badge with a lock.

### Inputs
43px minimum height, 10×13px padding, an Input Edge border and a 0.75rem radius. Focus turns the border Ink Black and adds a 3px wash at 9% opacity. Errors use Error Red with a destructive ring. The password field has an inline eye toggle.

### Empty and error states
Centred, with a 66px rounded (20px) icon well in Subtle Fill (Error Wash for errors), a 19px heading at weight 750, a short muted hint and one outline action. Error headings are kind and recovery is always one button away ("A little interruption." → Try again).

### Appearance switch
One `role="switch"` button: a sun or moon icon, a label, and a 30×18 track with a 12px knob that slides 12px in 180ms ease-out. It follows the device until someone flips it.

### Landing writing sample
A floating Card White panel (20px radius) over the lake, with a prompt you can shuffle, a 280-character textarea and Preview/Edit. Nothing is saved, and the card says so.

## Do's and Don'ts

### Do:
- **Do** keep app surfaces graphite on paper: Ink Black (#171717) text, Card White (#ffffff) panels and Hairline (#e9e9e9) dividers, with the dark equivalents.
- **Do** separate content with 1px hairlines and fill steps (Subtle #f6f6f6 → Selected #ededed) instead of shadows.
- **Do** label visibility in words, with a lock or people icon: "Only you", "Members".
- **Do** use Georgia only for landing display and headline moments, with the second phrase in italic Lake Teal (#287269 / #ace5da).
- **Do** keep app text at 11px or larger, and post bodies at 15px with 1.8 line-height.
- **Do** wrap all motion in `prefers-reduced-motion: no-preference` and ease out with `cubic-bezier(0.2, 0.78, 0.22, 1)`.

### Don't:
- **Don't** bring lakeside colours or the landscape into the signed-in app without deciding to change the design system first.
- **Don't** add shadows to post cards, the main panel or sidebar notes.
- **Don't** put small all-caps labels above headings.
- **Don't** use colour as the only signal for state. Pair it with text or an icon.
- **Don't** use emoji or Unicode symbols as icons. Use Lucide icons at 1.7–2.2 stroke.
