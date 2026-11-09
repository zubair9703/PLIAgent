# Labels to check in `dataset/`

Found on 2026-11-09 while choosing reference examples. The dataset has not been changed, and none of these boxes are in the reference gallery.

The inspection covered every box in the four rare classes and the 64 most visually different boxes in each of the other six: 489 of 3,053 boxes. Other wrong labels may exist.

## Look wrong

| Class | Site | File | Box (x_min, y_min, x_max, y_max) | What the crop shows |
| --- | --- | --- | --- | --- |
| Arcing horns | 220KVT2SA | `DJI_20260329165017_0027_Z_JPG.rf.PDhzWXTPrnE8oGyoQyNy.JPG` | [2740, 908, 2856, 1004] | Box covers a tower plate and grass; no horn inside. |
| Jumper Cable - Perfect | 400KVT2SA | `DJI_20260329095625_0041_Z_JPG.rf.0X7LLnzK1cjNSYt8ivj8.JPG` | [4384, 0, 4791, 315] | Box follows a shadow on the ground, not a cable. |
| Jumper Cable - Perfect | 135KVT2 | `DJI_20260329113528_0040_Z_JPG.rf.175grhp4bpPRPRg3XEGW.JPG` | [580, 3688, 660, 3888] | Box covers foliage; no cable visible. |
| PG clamp | 135KVT2 | `DJI_20260329113426_0033_Z_JPG.rf.tNQ2Q8bLFUbKiQ1NV2fV.JPG` | [1980, 548, 2036, 620] | Lattice members and cables; no clamp visible. |
| PG clamp | 135KVT2 | `DJI_20260329113426_0033_Z_JPG.rf.tNQ2Q8bLFUbKiQ1NV2fV.JPG` | [3508, 596, 3596, 656] | Cable corner over a plate; no clamp visible. |
| PG clamp | 135KVT2 | `DJI_20260329113426_0033_Z_JPG.rf.tNQ2Q8bLFUbKiQ1NV2fV.JPG` | [2664, 932, 2720, 972] | Parallel cables only; no clamp visible. |
| Vibration Damper | 220KVT1SA | `DJI_20260329164210_0015_Z_JPG.rf.Tv9pnmDOY2dG8xTAkIOE.JPG` | [2394, 778, 2435, 805] | Conductor over rock; no damper visible. |

## Doubtful

| Class | Site | File | Box (x_min, y_min, x_max, y_max) | What the crop shows |
| --- | --- | --- | --- | --- |
| Coronary Ring | 400KVT2SB | `DJI_20260328162327_0002_Z_JPG.rf.g0d8LJtYds7Eyk4ylYrg.JPG` | [2614, 1388, 2644, 1423] | Mostly lattice; at most a small part of a ring. |
| Cotter pin missing | 400KVT2SB | `DJI_20260328163336_0067_Z_JPG.rf.lXs3gs4IbQrtEUa5f3OA.JPG` | [2449, 2725, 2479, 2757] | Dark blur; an empty mounting cannot be confirmed. |
| Earthing Wire | 220KVT2SA | `DJI_20260329165210_0034_Z_JPG.rf.Di00gPl7n6at3rTAP7aK.JPG` | [3685, 2061, 3827, 2116] | Short stub of stranded cable, unlike the arched loops. |
| Earthing Wire | 400KVT2SA | `DJI_20260329095132_0028_Z_JPG.rf.WkxKv6aIdEonYBP8YFwo.JPG` | [2633, 1602, 2986, 3582] | Tall box along a tower leg; any wire inside is unclear. |
| Insulator - Perfect | 220KVT1SA | `DJI_20260329164210_0015_Z_JPG.rf.Tv9pnmDOY2dG8xTAkIOE.JPG` | [2548, 2691, 2583, 2737] | Metal end fitting; no discs visible. |
| Insulator - Perfect | 220KVT1SA | `DJI_20260329164210_0015_Z_JPG.rf.Tv9pnmDOY2dG8xTAkIOE.JPG` | [2620, 2705, 2650, 2740] | Metal end fitting; no discs visible. |
| Jumper Cable - Perfect | 135KVT2 | `DJI_20260329113510_0037_Z_JPG.rf.J95N9GstVyoRfHB3qJjt.JPG` | [1576, 3800, 1660, 3888] | Short dark edge; could be cable or lattice. |
| Vibration Damper | 220KVT1SA | `DJI_20260329164210_0015_Z_JPG.rf.Tv9pnmDOY2dG8xTAkIOE.JPG` | [2395, 935, 2441, 960] | Too blurred to identify. |
