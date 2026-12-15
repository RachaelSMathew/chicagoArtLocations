# index.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import sys
from CoreKDFunctions import (
    createKDTree,
    newsearch,
    whichAxisSplitShouldBe,
    isTreeBalanced,
    getCoordinates,
)
import time
import os
from haversine import haversine, Unit

if (
    os.getenv("NODE_ENV") != "production"
):  ## https://allanderek.github.io/posts/import-placement/
    from opensearch import (
        searchIndex,
        addResultToIndex,
    )

sys.path.append(".")  ## appends . to end of PYTHONPATH
app = FastAPI()

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

kdTree = None


@app.on_event("startup")  # Runs once at startup, after server/uvicorn.run starts
def startup_event():
    global kdTree
    muralCoords = getCoordinates(
        "https://data.cityofchicago.org/resource/we8h-apcf.json"
    )
    kdTree = createKDTree(muralCoords, whichAxisSplitShouldBe(muralCoords))
    if os.getenv("NODE_ENV") != "production":
        addResultToIndex(muralCoords)  # add to opensearch index
        print(isTreeBalanced(kdTree))


def isMatchProd(artwork, searchQuery, isExactSearch):
    if (
        isExactSearch
        and artwork.get("artwork_title", "").lower()
        == searchQuery.replace('"', "").lower()
    ):
        return True
    resultConcatenated = (
        artwork.get("artwork_title", "")
        + " "
        + artwork.get("artist_credit", "")
        + " "
        + artwork.get("description_of_artwork", "")
        + " "
        + artwork.get("street_address", "")
    )
    return searchQuery.lower() in resultConcatenated.lower()


## The FE asks for the next page with minDistance = (distance of the last result) + SAME_SPOT_MILES,
## so a page must never end partway through results that are within SAME_SPOT_MILES of each
## other (e.g. several artworks at the exact same coordinates), or the rest would be skipped.
SAME_SPOT_MILES = 0.0001  ## must match the + 0.0001 in loadMoreResults (SearchResultsProvider.js)


## returns the pageSize closest results that are at least minDistance away and pass isMatch,
## closest first. The page can be a little longer than pageSize: it also includes any matches
## within SAME_SPOT_MILES of its last result, so the next page doesn't skip them.
def closestMatches(lat, long, minDistance, isMatch, pageSize=20):
    k = pageSize + 1  ## one extra point to check whether the next point is at the same spot
    while True:
        ## k closest points that are at least minDistance away, closest first
        nearest = newsearch(lat, long, minDistance, k)
        matches = [result for result in nearest if isMatch(result[1])]
        ranOut = len(nearest) < k  ## newsearch returned every point there is
        if len(matches) >= pageSize:
            page = matches[:pageSize]
            for result in matches[pageSize:]:
                if result[0] > page[-1][0] + SAME_SPOT_MILES:
                    break
                page.append(result)  ## same spot as the last result: keep them together
            ## only safe to stop if every point up to the page's end has been checked
            if ranOut or nearest[-1][0] > page[-1][0] + SAME_SPOT_MILES:
                return page
        elif ranOut:
            return matches
        k *= 2  ## not enough matches yet: look at twice as many points


## handles basic search and exact search when searching in production env
## (uses closestMatches, so every scroll loads a full page of 20 matches)
def searchingWithQueryProd(searchQuery, lat, long, minDistance):
    isExactSearch = (
        len(searchQuery) > 1 and searchQuery[-1] == '"' and searchQuery[0] == '"'
    )
    return closestMatches(
        lat,
        long,
        minDistance,
        lambda artwork: isMatchProd(artwork, searchQuery, isExactSearch),
    )


def updateScoreBasedOnDistance(results, lat, long):
    for result in results:
        dist_mi = haversine(
            (result["_source"]["latitude"], result["_source"]["longitude"]),
            (lat, long),
            unit=Unit.MILES,
        )
        geo_score = 1 / (1 + dist_mi)
        ## closer = higher
        result["_score"] = (0.90 * result["_score"]) + (0.10 * geo_score)
    ## sort results based on updated score
    results.sort(key=lambda x: x["_score"], reverse=True)  ## O(nlogn)


## handles exact search and return all results from opensearch at once
def searchingWithQueryDev(searchQuery, lat, long, minDistance):
    opensearchReturn = (
        searchIndex(searchQuery, lat, long, minDistance).get("hits", []).get("hits", [])
    )
    if not (len(searchQuery) > 0 and searchQuery[-1] == '"' and searchQuery[0] == '"'):
        updateScoreBasedOnDistance(opensearchReturn, lat, long)
    resultsFormatted = []
    for i in opensearchReturn:
        newFormatted = []
        newFormatted.append(
            haversine(
                (i["_source"]["latitude"], i["_source"]["longitude"]),
                (lat, long),
                unit=Unit.MILES,
            )
        )
        i["mural_registration_id"] = i["_id"]
        i["location"] = {
            "type": "Point",
            "coordinates": [i["_source"]["longitude"], i["_source"]["latitude"]],
        }
        i.update(i["_source"])
        del i["_source"]
        del i["_index"]
        del i["_id"]
        del i["_score"]
        newFormatted.append(i)
        resultsFormatted.append(newFormatted)
    return resultsFormatted


# This runs EVERY time someone visits /api/search
@app.get("/newsearch/")
async def search(
    lat: float, long: float, minDistance: float = 0, searchQuery: str = ""
):
    start_time = time.time()
    if searchQuery == "":
        ## no query: KD tree only (both envs), the 20 nearest points at least minDistance away
        results = closestMatches(lat, long, minDistance, lambda artwork: True)
    elif os.getenv("NODE_ENV") == "production":
        ## prod query: the 20 closest matches from the KD tree
        results = searchingWithQueryProd(searchQuery, lat, long, minDistance)
    else:
        ## dev query: OpenSearch only, the KD tree is not needed
        isExactSearch = (
            len(searchQuery) > 1 and searchQuery[-1] == '"' and searchQuery[0] == '"'
        )
        if isExactSearch:
            ## exact search returns all results at once, so there is no next page
            results = (
                []
                if minDistance > 0
                else searchingWithQueryDev(searchQuery, lat, long, minDistance)
            )
        else:
            results = searchingWithQueryDev(searchQuery, lat, long, minDistance)[:20]
    return {
        "results": results,
        "count": len(results),
        "time_seconds": time.time() - start_time,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app, host="0.0.0.0", port=8000
    )  # This starts server(does not happen at every request), blocks forever
