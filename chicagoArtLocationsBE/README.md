## Pipeline
1. When the FastAPI server starts on Render, it downloads the [chicago coordinates json](https://data.cityofchicago.org/resource/we8h-apcf.json) and builds a KD Tree in memory (nothing is saved to disk)
2. KD Tree: finds the n closest locations to the current location with a minimum distance of minDistance 
3. In Development env: Opensearch is __only used locally__ ([why?](https://github.com/RachaelSMathew/chicagoArtLocations/blob/main/chicagoArtLocationsBE/README.md#why-im-using-opensearch-locally-only-the-bill)) to do advanced search of the description, artists name, location etc.
4. In Prod env: Basic search is used which involves searching for the query within the concatenated version of mural fields.
5. If you click on a map marker or a search result --> Exact search is used to find results whose artwork_title field matches the query (this is done in both [prod](https://github.com/RachaelSMathew/chicagoArtLocations/blob/af32cc9/chicagoArtLocationsBE/index.py#L73-L76) and [dev](https://github.com/RachaelSMathew/chicagoArtLocations/blob/af32cc9/chicagoArtLocationsBE/opensearch.py#L189-L192))
   - prod: the whole title has to match
   - dev: OpenSearch's `match_phrase`, so the phrase can appear anywhere in the title

## Render
- using FREE tier --> web service instance spins down after 15 min. of inactivity
- When you push to GitHub, Render redeploys using the build and start commands set in Render's settings (e.g., `pip install -r requirements.txt` and `python3 index.py`)
  - Render does not run the GitHub workflow. The workflow only runs `pytest` on GitHub.
  - KD tree is not created on every API GET Request 
<img width="437" alt="Screenshot 2026-01-18 at 8 53 31 PM" src="https://github.com/user-attachments/assets/d1f597dd-dfd8-4d12-9125-21f3357f6a35" />
<img width="411" alt="Screenshot 2026-01-18 at 11 22 03 PM" src="https://github.com/user-attachments/assets/54c8e907-0063-44fd-a69a-0fe0d6215031" />

How Render accesses env variables: in UI settings
<img width="1396" height="654" alt="Screenshot 2026-01-19 at 1 22 35 AM" src="https://github.com/user-attachments/assets/558ef90d-4bca-4af5-b27b-928e7a3e208a" />

How GitHub accesses env variables:
In repo secrets and defining env variables in the GitHub workflow yml file 

<img width="584" height="424" alt="Screenshot 2026-01-19 at 1 21 25 AM" src="https://github.com/user-attachments/assets/86a94ce3-b951-4236-8418-759d9eaa3f13" />

## How to make KD Tree more accurate and faster
**Note**: KD Trees guarantee they will return the K closest points to the query point, but on their own <ins>will not guarantee that those K points will be returned in order</ins>. Here, a max-heap capped at k keeps the k closest points found so far (the farthest of them is on top), and is emptied into an array from the last index to the first, so results come back sorted from closest to farthest.

**KD tree pruning**: Pruning should ask: "Is the distance to the splitting line farther than the worst of my current top-k results?" If yes, nothing on the other side can beat them, so skip it. The old check compared two nodes' positions on one axis instead (and `getNearest()` never returned a node), so every search visited all 485 nodes. It also needed the heap to be capped at k, so that a "worst of my top k" exists to compare against. Now a search visits about 70-130 nodes (median) instead of all 485.

Want to test accuracy of my KDTree?: command `pytest` in root directory will run `chicagoArtLocationsBE/test_material/kd_tree_validity_test.py`, which checks that the KD tree returns the same 50 closest points as brute force (it checks the set of points, not their order)

- [x] split on axis that has more variance
    - this results in better spatial partitioning, and the tree will be more balanced
    - this is being done using the [whichAxisSplitShouldBe function](https://github.com/RachaelSMathew/chicagoArtLocations/blob/main/chicagoArtLocationsBE/CoreKDFunctions.py#L19)

- [ ] using a bucket pr KD tree (i.e., [an rednaxela tree](https://gitlab.com/agschultz/robocode-knn-benchmark/-/blob/master/ags/utils/dataStructures/trees/thirdGenKD/KdTree.java?ref_type=heads) where only leaf nodes store data) 

## Opensearch

### Why Opensearch?

- The SPEED([source](https://opensearch.org/blog/opensearch-3-3-performance-innovations-for-ai-search-solutions/))
  - latency for text queries is 6ms for OS 3.3
  - Hybrid search
    - latency is 400ms at most for OS 3.1
  - Concurrent Segment Search used in accelerating vector search
    - reduce latency by executing a query at the same time across multiple segments within a shard (rather than sequentially)

### How Opensearch is used for search

**Configuration**:

[Hybrid Search](https://docs.opensearch.org/latest/vector-search/ai-search/hybrid-search/index/#step-5-search-the-index-using-hybrid-search) within Opensearch

- keyword search (`multi_match`) on the title, artist, description, address, and other fields (weight of 0.8)
- semantic search on description_embedding and title_embedding (weight of 0.1 each)

If no search query from FE ---> 
  1. the KD tree returns the 20 closest results (at least minDistance away) from this API endpoint(`/newsearch/?lat=${latitude}&long=${longitude}&minDistance=${minDistance}&searchQuery=`)

If there is search query from FE ---> 
  1. Do a hybrid Opensearch query with that search query and keep results with a score of at least 0.1 (and at least minDistance away)
  2. Re-score each result as 90% relevance and 10% closeness (updateScoreBasedOnDistance) and return the top 20

If there is an exact search from FE --->
  1. Do a `match_phrase` query on artwork_title (no hybrid query and no minimum score)
  2. Re-format the results into the art location dictionary type
  3. return them all to FE (no pagination: scroll requests with minDistance > 0 return nothing)

### Using closeness to the target location as a part of the score in the hybrid query (i.e., a decay to the score for further locations) 

I was initially not using geo_point for my lat/long, so I use script_score
```
                        {
                            "script_score": {
                                "script": {
                                    "source": """
                                        try {
                                            double lat1 = params.lat;
                                            double lon1 = params.lon;
                                            double lat2 = doc['latitude'].value;
                                            double lon2 = doc['longitude'].value;
                                            double dLat = Math.toRadians(lat2 - lat1);
                                            double dLon = Math.toRadians(lon2 - lon1);
                                            double a = Math.sin(dLat/2) * Math.sin(dLat/2) +
                                            Math.cos(Math.toRadians(lat1)) *
                                            Math.cos(Math.toRadians(lat2)) *
                                            Math.sin(dLon/2) * Math.sin(dLon/2);
                                            double dist_km = 6371 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1-a));
                                            double geo_score = 1 / (1 + dist_km); // closer = higher
                                            return _score * geo_score;
                                        } catch (Exception e) {
                                            return _score;
                                        }
                                    """,
                                    "params": {"lat": lat, "lon": long},
                                },
                            },
                        },
```
This is treated as another weight in the hybrid query 
But open search doesn’t accept script_score as a hybrid sub-query

Added a type geo_point to mappings:
```
      "location": {
        "type": "geo_point"
      },
```
<img width="496" height="122" alt="Screenshot 2026-06-14 at 11 18 42 PM" src="https://github.com/user-attachments/assets/f8dbdb25-e407-4000-940a-03131845d60e" />

Tried with geo_point and function_score as another hybrid query weight, and still does not work: OpenSearch is very restrictive 
```
                        {
                            "function_score": {
                                "query": {"match_all": {}},
                                "gauss": {
                                    "location": {
                                        "origin": {"lat": lat, "lon": long},
                                        "scale": "10km",
                                        "decay": 0.5,
                                    }
                                },
                            }
                        },
```

**Solution**:
- used geo_point to restrict all the results I got from OpenSearch to be more than minDistance
<img width="774" height="226" alt="Screenshot 2026-06-14 at 11 20 21 PM" src="https://github.com/user-attachments/assets/bc1f1552-9045-4330-90ea-cf2de99ea37f" />
- Post-OpenSearch query I did a function to update the score of each result based on its distance to the target (i.e., function updateScoreBasedOnDistance)

### If OpenSearch has vector search, why not use that instead of a KD Tree?
- wanted to challenge myself with a new data structure
- opensearch's vector search uses [L2 Euclidean distance](https://docs.opensearch.org/latest/vector-search/getting-started/index/#step-1-create-a-vector-index) and not haversine distance
- opensearch's vector search is *approximate* KNN (HNSW), built for high-dimensional vectors like the 384-dimension embeddings --> an exact KD tree is a better fit for 2-D coordinates

<img width="413" height="187" alt="Screenshot 2026-02-01 at 9 38 27 PM" src="https://github.com/user-attachments/assets/9423ab95-1ffe-431d-83d5-4cb97695c4a9" />


### Making search in OpenSearch case-insensitive 

#### Analysis during index time:

Happens when a field is mapped as text in OpenSearch:

```
{
  "mappings": {
    "properties": {
      "product_name": {
        "type": "text"
      }
    }
  }
}
```

Standard analysis (default analyzer) makes the text in the document case insensitive (lowercased)
  --> when you do match or query_string against the text field, it's analyzed as lowercase

#### Analysis during query time: 

`("analyzer": "standard”)` in the query **but** lower performance
```
{
  "query": {
    "query_string": {
      "query": "BlUe ShOeS",
      "analyzer": "standard"
    }
  }
}
```
### Exact search

#### Partial matching in OpenSearch
- Match query and multi_match

	match: used for partial matching of a single field

```
	{
 		"query": {
  		 	"match": {
				"title": "wind"
    			}
 		 }
	}
```

match on a `text` field: analyzes the search query and returns docs that have fields that contain the analyzed search query
  
match on `keyword` field(exact search): returns docs that have fields that fully contain the search query 


#### Exact matching in Opensearch

Goal: find search results whose title contains an exact match of the search query

Used when: someone searches with `"` surrounding it. 

What the code uses: `artwork_title` is mapped as `text`, and exact search uses `match_phrase` on `artwork_title` only, so the phrase can appear anywhere in the title (e.g., `"Flight"` matches "Flight Patterns"). In production (no OpenSearch), the whole title has to match.

Other options I looked at:

- Keyword type in OpenSearch index mapping 
```
"mappings": {
    "properties": {
      "artwork_title": {
        "type": “keyword”    ——> artwork_title is NOT analyzed
      },                     ---> using "type": "text" will analyze 
    }
}
```
When searching: use [term query](https://docs.opensearch.org/latest/query-dsl/term/term/#parameters) only on keyword fields

- searching for **exact sequence of words** within a larger phrase: `match_phrase`

	search query and field in OpenSearch (in this case, title) is analyzed

```
{ “query”: {
	“match_phrase”: {
		“title”: “exact query search”
	}
}
```

- How to do match_phrase on multiple fields?

	use multi_match query with the type `phrase`
```
{
  "query": {
    "multi_match": {
      "query": QUERY, 
       "type" : "phrase",
      "fields": [
        FIELDS_STRINGS
      ]
    }
  }
}
```

### Hybrid search in OpenSearch and memory issues when doing automated requests from Python client 
Goal: combining keyword search with semantic search (i.e., comparing embeddings). 
- a keyword search on the title, description, artist, address, and other fields of an art result (weight of 80% in search pipeline)
- a semantic search on the title and description embeddings of an art result (weight of 10% each in search pipeline)

I was initially wanting to automate the process of creating the index, the search pipeline, the ingest pipeline(see opensearch.py) but that kept on causing OOM errors and `Connection refused errors`

`opensearchpy.exceptions.ConnectionError: ConnectionError(<urllib3.connection.HTTPSConnection object at 0x150d4a150>: Failed to establish a new connection`

I kept getting `opensearchpy.exceptions.TransportError: TransportError(429, 'circuit_breaking_exception', 'Memory Circuit Breaker is open, please check your resources!’)`

Maybe it's a **timing issue**

One solution I tried: Add sleep intervals between each function!

### My old Python client approach (simultaneous pressure):
Time 0s: OpenSearch starts up

Time 5s: Python client connects + model download starts + pipeline creation attempts

Time 6s: CIRCUIT BREAKER TRIPS (too much simultaneous pressure)

<img width="584" height="273" alt="Screenshot 2026-02-23 at 11 05 34 PM" src="https://github.com/user-attachments/assets/dd7ded42-11ff-45ce-942b-8d9235676da1" />

### Dashboards approach (sequential pressure):
Time 0s: OpenSearch starts up  

Time 30s: You manually register model (completes)

Time 60s: You manually create pipeline (completes) 

Time 90s: You manually create index (completes)


### New Python client approach:

```
  registerModel()
  time.sleep(30)  # wait for model to fully download and load
  createIngestPipeline()
  time.sleep(10)  # wait for pipeline creation to complete
  createSearchPipeline()
  time.sleep(10)  # wait for search pipeline creation to complete
  createIndex()  # only create opensearch index in development
  time.sleep(300)
  addResultToIndex(muralCoords)  # add to opensearch index
```

This still caused `'Memory Circuit Breaker is open, please check your resources!'`

Doing all these tasks through the client might cause OOM, because of the Python connection overhead 

**So the ML operations DO cause circuit breaker errors - the manual approach just avoids the simultaneous memory pressure that makes your Python client fail.**

Requests in Opensearch Dashboard API:
- Direct API calls avoid the **Python client's memory overhead**
- Model loading happens in the OpenSearch JVM, not your Python process

What happens when you send a model registration request from Python client to opensearch:
- Python client sends small JSON request to OpenSearch
- OpenSearch downloads the 400MB model from HuggingFace into its own JVM memory
- OpenSearch loads the model into memory
- Python client just gets back a model ID

| What works | Doesn't work |
| ------------- | ------------- |
| Running each step (create index, ingest pipeline, search pipeline, add results to index) on its own through the Python client | Running all the steps, including registering the model, back-to-back through the Python client: the memory circuit breaker trips |
### Why I'm using OpenSearch locally only: the bill

<img width="1149" height="450" alt="Screenshot 2026-01-20 at 11 59 07 PM" src="https://github.com/user-attachments/assets/c1b94a43-30c3-433c-8446-43e3a6c6608f" />

**Open search domain service** relies on instance types, storage, and ocu :(

<img width="279" height="362" alt="Screenshot 2026-01-22 at 10 36 17 PM" src="https://github.com/user-attachments/assets/4275de95-723e-4455-b8f5-779a94088763" /><img width="280" height="324" alt="Screenshot 2026-01-21 at 12 11 56 AM" src="https://github.com/user-attachments/assets/01bbef31-58ef-4c96-affe-67678b28543e" /><img width="286" height="361" alt="Screenshot 2026-01-21 at 5 39 52 PM" src="https://github.com/user-attachments/assets/1dcc3296-18ea-44b1-b81b-e02372a9f87d" />

#### [How AWS Serverless Pricing Works](https://aws.amazon.com/opensearch-service/pricing/)

<img width="438" height="443" alt="Screenshot 2026-02-14 at 4 42 18 PM" src="https://github.com/user-attachments/assets/993ff50e-6ced-4d0e-8bd2-7e29c751935b" />
<img width="1253" height="232" alt="Screenshot 2026-02-14 at 4 45 14 PM" src="https://github.com/user-attachments/assets/72b329ab-2f53-4f3a-9de6-8a8ae4f8c43d" />


#### How I set up OpenSearch Collections settings: 

<img width="932" height="673" alt="Screenshot 2026-01-20 at 11 53 25 PM" src="https://github.com/user-attachments/assets/580e8612-80a9-4971-8268-c6b9e4183f8c" />

<img width="1440" height="665" alt="Screenshot 2026-01-20 at 11 52 42 PM" src="https://github.com/user-attachments/assets/31d48fe6-0dcb-4338-a1f0-493e1052566e" />
<img width="1440" height="679" alt="Screenshot 2026-01-20 at 11 52 35 PM" src="https://github.com/user-attachments/assets/0dce3321-d4b0-4634-8c4d-41d82d0e61b7" />
<img width="1440" height="755" alt="Screenshot 2026-01-20 at 11 52 29 PM" src="https://github.com/user-attachments/assets/615fccd6-31f5-4850-aa6d-6c102935c8e2" />


Chicago-art data access policy for open search collection:
```
[
  {
    "Rules": [
      {
        "Resource": [
          "collection/chicago-art-installations"
        ],
        "Permission": [
          "aoss:CreateCollectionItems",
          "aoss:DeleteCollectionItems",
          "aoss:UpdateCollectionItems",
          "aoss:DescribeCollectionItems"
        ],
        "ResourceType": "collection"
      }
    ],
    "Principal": [
      "arn:aws:iam::<AWS_ACCOUNT_ID>:user/<IAM_USER_NAME>"
    ],
    "Description": "ChicagoArtAllowFullAccess_collection"
  },
  {
    "Rules": [
      {
        "Resource": [
          "index/chicago-art-installations/*"
        ],
        "Permission": [
          "aoss:CreateIndex",
          "aoss:DeleteIndex",
          "aoss:UpdateIndex",
          "aoss:DescribeIndex",
          "aoss:ReadDocument",
          "aoss:WriteDocument"
        ],
        "ResourceType": "index"
      }
    ],
    "Principal": [
      "arn:aws:iam::<AWS_ACCOUNT_ID>:user/<IAM_USER_NAME>"
    ],
    "Description": "ChicagoArtAllowFullAccess_index"
  }
]
```

# Example of a data point being stored in KDTree

```
{
  'mural_registration_id': '19117',
  'artist_credit': 'Chris Silva with Yollocalli',
  'artwork_title': 'Flight Patterns',
  'media': 'spray',
  'year_installed': '2018',
  'location_description': 'Lakeview Low Line',
  'street_address': '3410 N Southport Ave',
  'zip': '60657',
  'ward': '44',
  'affiliated_or_commissioning': 'Yollocalli Arts Reach',
  'description_of_artwork': 'Flight Patterns was done in collaboration with young Artists from Yollocalli Arts Reach. Our Yollocalli team created stencil designs, assisted in making on the fly color decisions, and helped to get everything painted while amping up the overall enjoyment factor of producing this vibrant piece of public art.',
  'community_areas': '57',
  'latitude': 41.94375528,
  'longitude': -87.66407359,
  'location': {
    'type': 'Point',
    'coordinates': [-87.66407359, 41.94375528]
  }
}
```


### Vocab

- cluster: group of nodes(i.e., individual server instances) (manager, coordinating, machine learning, data)
- node: a single instance of OS running on a machine, a single node has multiple shards from different indices
- index: collection of docs, like a table or relational DB
- shard: partition of a single OS index, primary and replica are allocated to a specific node (primary and replica will never be on the same node)
- segment: smaller unit of data storage within a shard, an immutable file structure that contains a subset of the shard's docs (shard is the bookshelf, segment is a single book)
- [OpenSearch analyzing](https://docs.opensearch.org/latest/analyzers/supported-analyzers/standard/#:~:text=Tokenization%3A%20Uses%20the%20standard%20tokenizer,matching%20regardless%20of%20input%20case.)
  - tokenization: receives a stream of characters and splits the text into individual tokens (usually a single word)
  - lowercasing: converting everything to lowercase 
