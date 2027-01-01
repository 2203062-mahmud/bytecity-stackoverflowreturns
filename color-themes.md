# Golden Hour: color themes

Three options based on the ByteCity AI Hackathon cover, each with a dark and a light theme. Pick one option and use both of its themes. Text, status and button colors all meet the 4.5:1 contrast standard.

## Token roles

| Token | Use for |
|---|---|
| bg | Page background |
| surface | Cards, panels, inputs |
| border | 1px dividers and outlines |
| text | Headings and body text |
| muted | Labels, captions, secondary text |
| primary | The one main button on a screen |
| on-primary | Text on the primary button |
| accent | Key numbers and highlights |
| success, warning, critical | Status only, always with a label or icon |

## A. Ink and amber (recommended)

Closest to the cover. Near-neutral base with one gold accent.

| Token | Dark | Light |
|---|---|---|
| bg | `#12111A` | `#F8F6F1` |
| surface | `#1B1A26` | `#FFFFFF` |
| border | `#2E2C3D` | `#E4DFD5` |
| text | `#F3F0EA` | `#1C1A27` |
| muted | `#A09CB0` | `#656173` |
| primary | `#F2B33D` | `#1C1A27` |
| on-primary | `#1A1408` | `#FFFFFF` |
| accent | `#E8775A` | `#9A5B00` |
| success | `#5BC98C` | `#1E7A4C` |
| warning | `#F2B33D` | `#8F5A00` |
| critical | `#FF6B61` | `#C4302B` |

```css
[data-theme="dark"] {
  color-scheme: dark;
  --bg: #12111A;
  --surface: #1B1A26;
  --border: #2E2C3D;
  --text: #F3F0EA;
  --muted: #A09CB0;
  --primary: #F2B33D;
  --on-primary: #1A1408;
  --accent: #E8775A;
  --success: #5BC98C;
  --warning: #F2B33D;
  --critical: #FF6B61;
}

[data-theme="light"] {
  color-scheme: light;
  --bg: #F8F6F1;
  --surface: #FFFFFF;
  --border: #E4DFD5;
  --text: #1C1A27;
  --muted: #656173;
  --primary: #1C1A27;
  --on-primary: #FFFFFF;
  --accent: #9A5B00;
  --success: #1E7A4C;
  --warning: #8F5A00;
  --critical: #C4302B;
}
```

## B. Dusk rose

Warmer and softer, built on the plum and rose in the logo.

| Token | Dark | Light |
|---|---|---|
| bg | `#171019` | `#FBF7F7` |
| surface | `#221926` | `#FFFFFF` |
| border | `#382B3D` | `#EADFE2` |
| text | `#F5EDF0` | `#2A1A2C` |
| muted | `#AD9DAF` | `#6F5F70` |
| primary | `#EE7F95` | `#B03558` |
| on-primary | `#2A0D16` | `#FFFFFF` |
| accent | `#F2B872` | `#95570F` |
| success | `#5BC98C` | `#1E7A4C` |
| warning | `#F2B33D` | `#8F5A00` |
| critical | `#FF6B61` | `#C4302B` |

```css
[data-theme="dark"] {
  color-scheme: dark;
  --bg: #171019;
  --surface: #221926;
  --border: #382B3D;
  --text: #F5EDF0;
  --muted: #AD9DAF;
  --primary: #EE7F95;
  --on-primary: #2A0D16;
  --accent: #F2B872;
  --success: #5BC98C;
  --warning: #F2B33D;
  --critical: #FF6B61;
}

[data-theme="light"] {
  color-scheme: light;
  --bg: #FBF7F7;
  --surface: #FFFFFF;
  --border: #EADFE2;
  --text: #2A1A2C;
  --muted: #6F5F70;
  --primary: #B03558;
  --on-primary: #FFFFFF;
  --accent: #95570F;
  --success: #1E7A4C;
  --warning: #8F5A00;
  --critical: #C4302B;
}
```

## C. River teal (chosen)

Adds teal, a new shade that contrasts with the sunset orange. `info` is for work in progress, such as "Investigating". Like the other status colors, it always has a label.

| Token | Dark | Light |
|---|---|---|
| bg | `#0E1518` | `#F5F7F6` |
| surface | `#162024` | `#FFFFFF` |
| border | `#27353A` | `#DBE3E1` |
| text | `#ECF2F1` | `#13211F` |
| muted | `#93A5A8` | `#566866` |
| primary | `#5CC2B3` | `#0F6B62` |
| on-primary | `#06201C` | `#FFFFFF` |
| accent | `#F5B083` | `#C24100` |
| success | `#5ABA3C` | `#2A7F12` |
| warning | `#FADF45` | `#5C4A00` |
| critical | `#F26C78` | `#A3193D` |
| info | `#6CAEF8` | `#2F69C4` |

```css
[data-theme="dark"] {
  color-scheme: dark;
  --bg: #0E1518;
  --surface: #162024;
  --border: #27353A;
  --text: #ECF2F1;
  --muted: #93A5A8;
  --primary: #5CC2B3;
  --on-primary: #06201C;
  --accent: #F5B083;
  --success: #5ABA3C;
  --warning: #FADF45;
  --critical: #F26C78;
  --info: #6CAEF8;
}

[data-theme="light"] {
  color-scheme: light;
  --bg: #F5F7F6;
  --surface: #FFFFFF;
  --border: #DBE3E1;
  --text: #13211F;
  --muted: #566866;
  --primary: #0F6B62;
  --on-primary: #FFFFFF;
  --accent: #C24100;
  --success: #2A7F12;
  --warning: #5C4A00;
  --critical: #A3193D;
  --info: #2F69C4;
}
```

## Theme switch

Put this in `<head>`, before the stylesheet, so the page does not flash the wrong theme.

```html
<script>
  const query = matchMedia('(prefers-color-scheme: dark)');
  let saved = null;
  try { saved = localStorage.getItem('theme'); } catch {}
  document.documentElement.dataset.theme =
    saved || (query.matches ? 'dark' : 'light');

  function toggleTheme() {
    const root = document.documentElement;
    root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem('theme', root.dataset.theme); } catch {}
  }
</script>
```

## UI rules

- **Color:** One primary button per screen. Use color only where it means something. No purple-blue gradients, glows, glass cards or gradient text.
- **Depth:** 1px borders instead of shadows. 8px radius on controls, 12px on cards.
- **Type:** One typeface, such as Instrument Sans or Manrope, in two weights. Use `font-variant-numeric: tabular-nums` for numbers.
- **Layout:** One element dominates each screen. Avoid rows of identical icon cards.
- **Copy:** Real labels such as "Unit 07 delayed", not slogans. No emoji as icons.
- **Theme nod:** Use a striped sun once, on the login or empty screen.
