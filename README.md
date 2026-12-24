# Runline

[Open Runline on Vercel](https://runline-peach.vercel.app/) · [Watch a local screen recording](Runline.mp4).

Draw a shape in one stroke or choose one of six presets. Choose **Run size** to set a target of 1–10 km. **All 6 cities** gives each city its own search and shows its best available route. Select one city for up to five alternatives. The selected route shows its measured distance and difference from the target. A city can drop out when no connected route comes within 10%. Use **City view** or the minus button to find the route in context. Tap **Route view** to return. Expand the Qdrant row to inspect individual search times. Use **Sketch** to compare the original with the street trace, **Poster** for a PNG, and **GPX** for the track.

![Runline finding a heart in San Francisco](Runline.jpg)

## What is being searched

There are 99,388 overlapping street maps derived from 3,308,809 edges in central areas of six cities. The presets contain only drawings. The map locations and paths are computed at request time.

Each city gets its own filtered [Qdrant query](https://qdrant.tech/documentation/search/hybrid-queries/). Up to six requests run concurrently. A 432-dimensional orientation grid retrieves up to 220 placements. [Multivector MaxSim](https://qdrant.tech/documentation/manage-data/vectors/#multivectors) compares 23 points along the stroke with local street samples. The dot product includes twice the position dot product minus the squared street sample norm, plus an orientation term. For each fixed query point this orders the samples by squared distance with a preference for similar directions.

The router tries to connect successive checkpoints using only edges of the extracted graph. It keeps multiple possible street vertices at each step. Ranking penalizes shape error, retracing, and excess length. When a distance is selected, the system estimates scale from stroke length, searches the nearest indexed scale, and iteratively adjusts the sketch using the measured length of the path. Each row of the timing log shows the individual server-reported Qdrant time. The headline shows the median of the engine-reported query times for the selected cities. Batch elapsed includes queueing in the application, dispatch, and receipt of the last response. Planning runs separately. The first usable street layer comes from the faster of the static map tiles and the full geometry response. The animation waits for that layer. The full geometry supplies street labels and high-resolution poster output.

## Live progress

POST the sketch to `/draw` with `Accept: text/event-stream` to receive `start`, one `city` event per completed query, `search`, one `planned` event per city, and `done` with the usual result. An `error` event ends a failed stream. Clients requesting JSON still receive a single response. The progress bar counts completed stages. Individual cities can take very different amounts of time.

**HTTP total** measures the successful drawing request in the browser, including Qdrant, routing, transport, and reading the response. It excludes earlier retries and the separate street map fetch. The median appears as soon as the application receives the last search response. The map loader stays up until preview tiles or full street geometry are ready.

Run `RUNLINE_URL=http://127.0.0.1:8812 python stream_test.py` to check both protocols against a running instance.

## Run locally

On an Apple Silicon Mac with uv installed, run `./Start.command` from the repository. It creates a local Python environment, downloads a pinned Qdrant binary if needed, builds the index and generates local preview tiles on first launch. For Linux, start Qdrant 1.20.3 on loopback port 6394, then run the following commands from the repository root with Python 3.12 in a virtual environment.

```sh
python -m pip install -r requirements.txt
python basemap.py
python atlas.py
python -m uvicorn app:app --host 127.0.0.1 --port 8812
```

[Open the local site](http://127.0.0.1:8812/). The preview tiles are generated from the included data. The city overview uses Leaflet and requests OpenStreetMap tiles on demand. No location permissions are needed.

## Hosted timing sample

[Six consecutive requests through Vercel](hosted-sample.json) covered three drawings with and without a 5 km target. Median Qdrant time across the 36 individual city searches was 54.64 ms. Median elapsed time for six parallel searches was 89.35 ms. Route planning took a median 620 ms and the full HTTP draw request took a median 881 ms. These are separate medians. They exclude map loading and do not predict performance under concurrent traffic. The screen recording shows a local run. To measure the hosted service, run `python benchmark.py --url https://runline-peach.vercel.app`.

## Local tests

- [Distance checks](distances.json) cover six preset drawings at 1, 3, 5, and 10 km in all six cities. All 144 routes were connected. Median absolute distance error was 0.66% and the largest was 7.5%. This measures distance, not visual fidelity. Short runs can lose most of the detail in a complicated sketch.
- [Placement comparison](evaluation.json) uses eight shapes, six cities, and four scale settings, including unrestricted scale. Each Qdrant shortlist and uniformly sampled baseline uses the same number of graph placements in the same city and scale filter. Both optimizers use the same ranking function. The comparison measures symmetric mean nearest-point distance between two 160-sample traces divided by map width. Qdrant had lower error in 151 of 189 paired cases. Median error was 1.55% of map width versus 1.80% for random placement. Only the Qdrant shortlist produced a route in the remaining three cases. These are development examples used to tune the index. This comparison tests retrieval against random placement, not another search engine.
- Run `python smoke.py` with Chrome and the server running to exercise drawing, filters, route switching, overlay, zoom, and exports. `python distance_checks.py` reads the live presets and tests routing. `python evaluate.py` repeats the placement comparison. Use `python city_test.py` for the map and timing panel. Run `python benchmark.py` to measure fresh searches through the API.

## Limits and data

Experimental GPS art only. Paths use an undirected graph with approximate pedestrian filters. They may include inaccessible streets, unsafe crossings, stairs, repeated segments, or closed paths. Verify the route before going out. The map uses a local projection and simplified context. The GPX contains the computed points without elevation or turn-by-turn instructions.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under ODbL. Derived street and building databases in data/ are distributed under the same license. The local inputs are [BBBike city extracts](https://download.bbbike.org/osm/bbbike/) under .runline/extracts. roads.py and blocks.py accept city keys from cities.py. atlas.py builds the Qdrant collection from the included graphs. The bundled fonts have license files in web/.

## Hosting

The [Vercel project](https://vercel.com/qdrant/runline) serves the files in web/. The three same-origin endpoints proxy to [Runline on Railway](https://railway.com/project/db47c96b-dcac-4132-af81-49e2c8e6e65c/service/d46e5b0c-60e4-414e-ac73-a10ced568e0e). Qdrant binds to loopback inside the container. Only the hosted API needs public ingress. Each image builds a fresh read-only dataset from the extracted graphs, so there is no writable user collection or separate database subscription. The container uses ephemeral storage. Runtime changes do not survive replacement.

The site sends sketch coordinates, target distance, and city selection to the hosted API. It does not ask for GPS location. Poster and GPX generation happen in the browser. The API does not persist the drawings. The hosting providers may maintain infrastructure logs. This is a public demo with limited concurrency. Check Railway usage before promoting it to a large audience.

Run `bash cloud/frontend.sh` to stage static files in .runline/vercel and `bash cloud/stage.sh` to stage the server in .runline/railway. Generated maps, credentials, and test captures stay out of Git. Verify the linked project in each staging directory before a release. The cloud build uses float32 for the two Qdrant vectors, while the Mac launcher defaults to float16 for a smaller local index. Floating point precision and tied scores can change placements. Set RUNLINE_URL for smoke.py and city_test.py to exercise a deployed origin. The benchmark accepts --url instead.
