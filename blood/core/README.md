# core

Opagent's pure logic in Blood. It has no clock, files, network or C. It holds [Search's app ranking](#app-ranking)
and its instant offline answers. The answers are ported from `app/src/main/java/com/folio/launcher/data/LocalAnswer.kt`:

| Typed | Answer |
|---|---|
| `80 + 20%` | `96` |
| `(1+2)×3÷4` | `2.25` |
| `6 feet in cm` | `182.88 cm` |
| `time in tokyo` | `21:00, Thu · Tokyo` |
| `23:30 uk to tokyo` | `07:30 (+1d) · Tokyo` |

```blood
let text = core.answer(query, now) { (zone, at) => my_offset(zone, at) }
```

`.None` means there is no instant answer.

## Time zones come from the phone

Blood has no copy of Android's time zone database, so the app's Android side supplies two things:

- `now`: seconds since 1970, in UTC.
- `offset_at(zone, at)`: how many seconds `zone` is ahead of UTC at the instant `at`, or `.None` if the phone doesn't
  know the zone. In Kotlin that is `ZoneId.of(zone).rules.getOffset(Instant.ofEpochSecond(at)).totalSeconds`.

`at` is never more than three days from `now`, so the app can send a small table of offsets and changes for that window
instead of calling back into Android. `place` in `time.blood` lists the zones. Everything else about time, including
the hour that clocks skip or repeat, is worked out here by `java.time`'s rules.

## Where it differs from the Kotlin version

- Day names are always English (`Thu`). Kotlin uses the phone's language.
- Answers above about 10,000,000,000,000,000 can end in different digits, because older Java versions don't always
  print the shortest form of a number: `10^23` comes out as `99999999999999990000000` there and as 1 and 23 zeros
  here. Both texts stand for the same stored value.
- Digits from other scripts (`٥`) are never read as numbers. On Android, Kotlin accepts them in a time such as
  `٥ london to tokyo`.

## App ranking

`rank*.blood` is the app search from `data/Ranking.kt` and `data/AppWords.kt`, with the same results in the same order.

```blood
let index = core.Index.of(apps)                               // when the app list changes
index.set_opens(row, core.opens_of(stamps, now, today))       // for each app, when opens change
index.set_picks(picks)                                        // when a pick is recorded
index.find(typed, mut found)                                  // on each key; keep `found` for the next one
let enter = found.top()                                       // `.None`: Enter searches Google
```

- `found.hits` is best first, and `hit.row` is the app's place in `apps`. With nothing typed it is empty: use
  `index.suggest(dock_keys, 16, mut rows)`.
- `apps` must come in the phone's A-Z order, which `AppRepository` already gives. Blood has no copy of the phone's
  sorting rules, so apps that rank the same keep the order they came in.
- `stamps` are the package's times from `Ranking.combinedLaunches`. If the phone sends its own sums instead, `score` is
  `Ranking.score`, and `last` is the latest open in the last 30 days.
- Hidden apps are left out of `suggest` but `find` still finds them, as in the Kotlin app. Paused apps rank like any
  other, so `App` has no field for it.
- While the Kotlin app is in use, a new everyday word goes in both `AppWords.kt` and `rank_words.blood`.

`find` allocates nothing once `found` has grown to size.

It differs from Kotlin only in characters that app names hardly use:

- The 460 compatibility ideographs (U+F900 to U+FAFF) aren't turned into their ordinary forms.
- Combining marks above U+FFFF, which belong to historic and minority scripts, are kept, except variation selectors.
- Vowel signs of Indian scripts typed in two parts aren't joined into one. Accents and Korean letters are.
- Accents and letters follow Unicode 15.0; Kotlin follows the phone's version.
- Only a label's first 64 words count towards words typed in another order.

## Check it

Uses Blood v0.0.24, by its own path:

```sh
cd blood/core
~/.blood/toolchains/v0.0.24/blood check .
~/.blood/toolchains/v0.0.24/blood lint
```
