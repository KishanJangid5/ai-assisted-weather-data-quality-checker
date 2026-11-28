# Evidence sheet (raw material for DECISIONS.md)

Facts and numbers from the data, so DECISIONS.md can be written in your own words.
Everything below can be checked by opening the CSV files. Times are UTC. Local time is
UTC−6 h from 9 March (daylight saving) and UTC−7 h before that.

## Every flag, with the numbers behind it

| Station | Finding | Key numbers |
|---|---|---|
| S02 | pressure step | +6.7 hPa between 21 Mar 17:10 and 17:20 UTC (11:10–11:20 local: "around 11 am"). Before the swap it matched the neighbours within ~0.7 hPa, so the old board was fine. |
| S03 | broken thermometer | stuck at 6.5 °C from 18 Mar 06:00 to 21 Mar 14:00 (481 readings); single readings of −40 (5 Mar 14:20, 2 Apr 22:10) and 85 (12 Mar 03:40, 8 Apr 09:50). Notebook said "nothing to report" (6 Mar) and "all good" (9 Apr). |
| S04 | rain gauge blocked | last tip 23 Mar 05:50; 0 mm on 29 Mar (neighbours' median 18 mm) and 30 Mar (11 mm); then 11.0 + 11.2 + 11.2 = 33.4 mm at 2 Apr 16:10–16:30 UTC (10:10 local: "cleaned it out around 10"). The others had about 31 mm in the meantime. |
| S04 | daytime temperature too warm | on sunny days, daytime difference to the neighbours rises about +1.5 °C from 9 Mar, then about +4.3 °C from 6 Apr (worst 9 Apr: +5.8 °C day vs night). Nights moved only +0.2 °C. Fence and shield post repainted 15 Mar. |
| S05 | humidity stuck at saturation | 99–105 % from 7 Mar 12:00 to 11 Mar 00:00 while neighbours' median fell to 8 % on sunny afternoons; 451 readings above 100 %. Matches "humidity says 100 all week when it's sunny". Recovered by itself at 01:00 on 11 Mar. |
| S05 | wrong latitude | stations.csv 39.57, GPS 39.7540 (1,146 fixes): 20.5 km apart, digits 5 and 7 swapped. |
| S06 | clock 6 h behind | GPS offset −21,599 s after the battery swap; 36 timestamps (10:10–16:00 on 24 Mar) appear twice; the sunlight peak independently moves 5 h 52 min early. "Clock showed the right time" = local time. |
| S07 | wind ×3.6 | wind is 0.28× the neighbours' median after ~26 Mar 15:40 (10 am local), 1.03× before → factor 3.6 = km/h per m/s. |
| S08 | gap | no data or GPS from 16 Mar 13:50 to 18 Mar 01:40 (35.7 h, 214 rows). "Came back in the evening" = 19:40 local. |
| S08 | re-sent day | all 144 rows of 5 Apr appended again after 11 Apr 23:50, identical. "Same day twice?" |
| S01 | keep: high station | 1,290 m above the others: −10.0 °C vs −8.4 °C expected from height; wind 1.6×; sunlight 1.07×. Snow notes: the sunlight readings look normal (the cleared panel is the power panel). |
| S01 | keep: snow in the gauge | 7.8, 5.6 and 5.4 mm recorded at −6 to −9 °C (4 Mar, 1 Apr, 4 Apr). |
| S02 | keep: noisy GPS link | 30 of 1,174 sentences fail checksum (2.6 %, others ≤ 0.7 %). |

## Material for each question

**01 The visit.** Candidates and what makes each one urgent or not:

- **S04.** Two hardware faults. The shield fault is still active, getting worse, and looks like real weather, so it can't be fixed by software. The rain gauge was cleaned but has no leaf guard.
- **S03.** The thermometer is failing intermittently (last bad reading 8 Apr). Its errors are obvious and are caught automatically.
- **S06.** The clock is a settings fix any volunteer can do. The "flat battery after the cloudy week" story doesn't fit the data: S06's sunlight 17–23 Mar was normal. Is the battery or charging failing?
- **S02, S07.** Corrections are reliable; the permanent fix is a setting or a calibration.
- **S08.** Missing data might be on the logger card.

**02 Least certain call.** Candidates where the evidence is genuinely mixed:

- **S04 temperature start date.**
  - The checker says 9 Mar. The repaint was on 15 Mar.
  - Days 9–13 Mar are already somewhat warm, but 6, 7 and 14 Mar are cloudy and noisy.
  - What would settle it: a side-by-side reading with a reference thermometer, or knowing whether the shield itself was painted.
- **S04 rain dump.**
  - Exclude, or redistribute the 33.4 mm over 29 Mar to 1 Apr?
  - What would settle it: confirming the funnel held standing water.
- **S01 snow.**
  - Is the gauge heated? If it is, real-time tips in −9 °C air are fine.
  - If it isn't, the timing is wrong.
- **S05 humidity start.**
  - The first reading above 100 % is at 12:10 on 7 Mar.
  - Earlier that morning, 98–100 % matched foggy neighbours.

**03 Where the AI was wrong.** Moments from this project's own AI chat, all in `ai_logs/`:

1. Early on, the AI called S03 "probably the clean station to compare the others against". Its thermometer turned out to be the worst in the network.
2. It suggested S01's "snow on the solar panel" could mean bad sunlight readings. The readings are normal; that panel powers the station.
3. The first sun-timing check showed every station's sunlight peak 20–45 min early. Days were being cut at UTC midnight, and Colorado's afternoon sun runs past it.
4. An early version flagged an S01 "pressure step" of −4.1 hPa on 3 Apr. It was a cold front: the pressure fell over two hours while the temperature dropped 7 °C. Fixed by requiring the step within 20 minutes.
5. An early version flagged S01 "daytime too cold" and a "−2.7 °C offset". That was mountain-vs-plains weather, not a fault. Fixed with sunny days only and the day-versus-night rule.
6. Wind threshold 1.5× missed a planted mph fault (×1.609) because of log smoothing. Lowered to 1.3×.
7. Random Python crashes were first treated as a code bug. A stress test showed the PC itself, an i9-13900K, was corrupting memory.

**04 Next year (500 stations).** Things to think about, not answers:

- runtime
- choosing neighbours by distance and similarity instead of "all others"
- ranking flags by impact so nobody needs to read them all
- auto-applying only corrections with independent confirmation (GPS + sun for clocks)
- what stays human: deciding which side of a step is right, hardware diagnoses, and anything that changes the climate record permanently

**05 By hand.** Use S04's longitude from stations.csv, 15° of longitude per hour, and the equation of time for 20 March (look it up). Why it is useful here: the sunlight peak should come at that UTC time, which is a clock check needing no GPS. It is how the S06 shift was confirmed independently.
