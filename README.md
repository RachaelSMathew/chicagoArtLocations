# Public art deserves more appreciation, but how do you know where to find it?

Using the [official Chicago city data catalog](https://data.cityofchicago.org/Parks-Recreation/Parks-Chicago-Park-District-Artworks-current-/e9ef-hrzb) to find which art locations are closest to a user's current location. I am using a KD Tree to find the closest locations efficiently instead of brute force (because there are 490 locations, which would take a while). To retrieve locations, I send a GET request to [this endpoint](https://data.cityofchicago.org/resource/we8h-apcf.json), which stores location data such as coordinates, artist name, description, etc. 

**How it works**: When the FastAPI app starts, it builds a KD tree in memory, and the FastAPI server is hosted on Render's free tier. After loading, the user sees results from the closest art location to the furthest (as the user scrolls down, the locations become further away). The user can use the search bar to find the closest points that also contain a certain keyword. If you use this project locally, the search bar allows exact, plain substring matches and semantic searches using OpenSearch's hybrid search. Production doesn't use OpenSearch; instead, it uses exact search or a plain substring match across title, artist, description, and address. Additionally, it checks locations in increments of 20 (i.e., if the first 20 locations don't contain a specific keyword, it moves on to the next 20, etc.). When the search query is in quotation marks, it performs an exact search, matching the artwork_title field to the query. Exact search (which can also be triggered by clicking a search result or a map marker) returns all results at once because it pulls directly from OpenSearch. 

**Note**: The very first time you enter the website, it may take a couple of minutes to load because the Render server, which stores the art location data (specifically the web service instance) **spins down after 15 min. of inactivity**

## Tools used
- BE
  - KD Tree
    - to find 20 closest locations to the current point
  - Bounded min-heap
    - sorts the 20 closest results from the KD tree 
    - has the same sorting runtime and storage as `array.sort()`
  - OpenSearch (only used locally)
    - uses advanced search to find a location that contains or partially contains the query search
    - Hybrid search: the search combines a keyword query over weighted fields (title ×2, artist ×2, description ×1.5, and so on) with neural queries on title and description embeddings (all-MiniLM-L6-v2, 384 dimensions). Scores are min-max normalized, weighted 0.8/0.2, then re-weighted locally to 90% relevance and 10% distance.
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
- clone repo
  - Front End:
    - `cd chicagoArtLocationsFE`
    - `npm i`
    - `npm run start`
  - Back end
    - `cd chicagoArtLocationsBE`
    - `make dev`
  - In [Opensearch Dashboard](http://localhost:5601/app/dev_tools#/console)
    - follow the API requests mentioned in this file(opensearch_commands_hybrid_search.json)
      - register and deploy a model
      - create the ingest pipeline (as art locations are added to the index, the ingest pipeline will add two new fields that store vector embedding version of the description and artwork_title field)
      - create the opensearch index (to store the collection of art locations)
      - create the search pipeline (normalization and combination of hybrid search results)
  - in opensearch.py, replace `modelId = None` with the modelId found here in OpenSearch Dashboards

 <img width="1429" height="471" alt="Screenshot 2026-05-05 at 1 08 18 AM" src="https://github.com/user-attachments/assets/ee505f8b-904d-47ca-b67a-241a8c3bbdfc" />

  - then in `chicagoArtLocationsBE` run `python3 index.py`
   
## Data inconsistencies in the JSON from the Chicago Data Portal
- Four instances of Alley Wall Project
- Two instances of Light the spark
- two instances of Where There Is Discord, Harmony:The Power of Art
- 32 instances of Las Puertas de Paseo Boricua


## Future Plans:
- When a user inputs a search query locally, right now OpenSearch only uses results that have a score of 0.1 or greater. I want to improve this search by dynamically lowering the OpenSearch filter score as the user scrolls down the search results on the front end. 
