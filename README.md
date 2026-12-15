# Public art deserves more appreciation, but how do you know where to find it?

Using the [official Chicago city data catalog](https://data.cityofchicago.org/Parks-Recreation/Parks-Chicago-Park-District-Artworks-current-/e9ef-hrzb) to find which art locations are closest to a user's current location. I am using a KD Tree to find the closest locations instead of brute force. With the dataset's 490 locations, brute force would still be fast, but a KD tree scales better as the data grows (and I wanted to build one from scratch). To retrieve locations, I send a GET request to [this endpoint](https://data.cityofchicago.org/resource/we8h-apcf.json), which stores location data such as coordinates, artist name, description, etc. 

**How it works**: When the FastAPI app starts, it downloads the art data from the Chicago Data Portal and builds a KD tree in memory. The FastAPI server is hosted on Render's free tier. After loading, the user sees results from the closest art location to the furthest (as the user scrolls down, the locations become further away). The user can use the search bar to find the closest points that also contain a certain keyword.
- **Locally**, the search bar uses OpenSearch's hybrid search: a keyword search (matching whole words) combined with a semantic search on the title and description.
- **In production**, OpenSearch isn't used. The search is a plain substring match across title, artist, description, and address. It checks the closest locations in batches of 20 (i.e., if the first 20 locations don't contain the keyword, it moves on to the next 20, etc.) and stops at the first batch that has at least one match, so a page of results can be short.
- **Exact search**: when the search query is in quotation marks, it performs an exact search on the artwork_title field. Exact search can also be triggered by clicking a search result or a map marker.
  - Locally, exact search uses OpenSearch's `match_phrase`, so the phrase can appear anywhere in the title, and all results are returned at once.
  - In production, the whole title has to match, and results are found the same way as a normal production search (closest batches first).

**Note**: The very first time you enter the website, it may take a couple of minutes to load. The backend is hosted on Render's free tier, which **spins down the server after 15 min. of inactivity**. When it wakes up, it re-downloads the art data from the Chicago Data Portal and rebuilds the KD tree in memory.

## Tools used
- BE
  - KD Tree
    - to find 20 closest locations to the current point
  - Min-heap (written from scratch)
    - holds the points the KD tree visits, ordered by distance, and the 20 closest are popped off in order
    - each push and pop is O(log n)
  - OpenSearch (only used locally)
    - uses advanced search to find a location that contains or partially contains the query search
    - Hybrid search: the search combines a keyword query over weighted fields (title ×2, artist ×2, description ×1.5, and so on) with neural queries on title and description embeddings (all-MiniLM-L6-v2, 384 dimensions). Scores are min-max normalized and combined with weights of 0.8 (keyword), 0.1 (description embedding), and 0.1 (title embedding), then re-weighted locally to 90% relevance and 10% distance.
  - Render
    -  hosts the FastAPI server
  - FastAPI
    - builds the KD Tree in memory on startup and serves the search endpoint (/newsearch/)
  - Python 
- FE
  - mapbox
  - React.js
  - axios
  - Bootstrap/react-bootstrap
  - framer-motion
  - styled-components
  - typewriter-effect

## How to run:
**Prerequisites**: Docker, Node.js, and Python 3.11 or newer (`opensearch-py-ml` needs a numpy version that requires Python 3.11+)

- clone repo
  - Front End:
    - `cd chicagoArtLocationsFE`
    - `npm i`
    - `npm run start`
  - Back end
    - `cd chicagoArtLocationsBE`
    - `make dev`
      - installs `requirements-dev.txt` and starts OpenSearch and OpenSearch Dashboards in Docker
      - **Note**: it also deletes this project's OpenSearch volumes, so the OpenSearch setup below has to be redone each time
  - In [OpenSearch Dashboards](http://localhost:5601/app/dev_tools#/console)
    - follow the API requests in `chicagoArtLocationsBE/opensearch_commands_hybrid_search.json`
      - register and deploy a model
      - create the ingest pipeline (as art locations are added to the index, the ingest pipeline will add two new fields that store vector embedding version of the description and artwork_title field)
      - create the opensearch index (to store the collection of art locations)
      - create the search pipeline (normalization and combination of hybrid search results)
  - in opensearch.py, replace the value of `model_id` with the model id found here in OpenSearch Dashboards:

    <img width="1429" height="471" alt="Screenshot 2026-05-05 at 1 08 18 AM" src="https://github.com/user-attachments/assets/ee505f8b-904d-47ca-b67a-241a8c3bbdfc" />

  - then in `chicagoArtLocationsBE` run `python3 index.py`

## Running the tests
- run `pytest` in the root directory to check that the KD tree returns the correct closest points (`chicagoArtLocationsBE/test_material/kd_tree_validity_test.py`)

## Data inconsistencies in the JSON from the Chicago Data Portal
(as of December 2026)
- 16 instances of Las Puertas de Paseo Boricua
- Four instances of Alley Wall Project
- Two instances of Where There Is Discord, Harmony: The Power of Art, spelled differently (`Harmony:The` and `Harmony; the`)
- 18 artworks have no title, and 15 are titled "untitled" or "Untitled"
- 1 location has its latitude and longitude swapped (the backend swaps them back)
- 5 locations fall outside Chicago and are dropped
- several artworks share the exact same coordinates (up to 10 at one spot)

## Known issues
- In production, each scroll only loads the matches found in the next batch of 20 closest locations, so a scroll can add just one or two results instead of 20.
- When several artworks share the same location and a page of results ends partway through them, the rest are skipped on the next scroll.
- Clicking a map marker or search result for an artwork with no title searches for `"undefined"`.


## Future Plans:
- When a user inputs a search query locally, right now OpenSearch only uses results that have a score of 0.1 or greater. I want to improve this search by dynamically lowering the OpenSearch filter score as the user scrolls down the search results on the front end. 
