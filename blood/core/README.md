# core

Opagent's pure logic in Blood. It has no clock, files, network or C. For now it holds Search's instant offline
answers, ported from `app/src/main/java/com/folio/launcher/data/LocalAnswer.kt`:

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

## Check it

Uses Blood v0.0.23, by its own path:

```sh
cd blood/core
~/.blood/toolchains/v0.0.23/blood check .
~/.blood/toolchains/v0.0.23/blood lint
```
