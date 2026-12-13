dev:
	pip3 install -r requirements-dev.txt && docker compose down -v --remove-orphans && docker compose up -d

## docker compose down -- stops and removes only this project's containers and network (from docker-compose.yml)
## -v -- also removes this project's volumes (opensearch-data1, opensearch-data2)
## --remove-orphans -- removes leftover containers from this project that are no longer in docker-compose.yml
## pip install -r requirements-dev.txt (installs requirements.txt plus local-only OpenSearch dependencies)
## python index.py (to get fast api started and server started)
## docker compose up -d (for open search container to start running locally) 

## Reason to use pip3 and python3:
## pip -> system's site-packages folder 
## python -> AWS CLI bundled python version (doesnt have access to site-packages folder)
