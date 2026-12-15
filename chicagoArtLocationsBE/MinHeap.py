import copy


## Min heap stored in a list: the closest point (smallest distance) is always at index 0.
## For a node at index i:
##   parent      = (i - 1) // 2
##   left child  = 2 * i + 1
##   right child = 2 * i + 2
class MinHeapTree:
    def __init__(self, val, dist, maxHeapSize):
        self.maxHeapSize = maxHeapSize  ## number of closest points convertToArr returns
        self.tree = []
        if val is not None and dist is not None:
            self.tree.append({"distance": dist, "value": val})

    def len(self):
        return len(self.tree)

    ## O(log(n)): add to the end, then move it up while it is smaller than its parent
    def append(self, val, dist):
        self.tree.append({"distance": dist, "value": val})
        index = len(self.tree) - 1
        while index > 0:
            parentIndex = (index - 1) // 2  ## same formula for odd and even indexes
            if self.tree[index]["distance"] < self.tree[parentIndex]["distance"]:
                self.tree[index], self.tree[parentIndex] = (
                    self.tree[parentIndex],
                    self.tree[index],
                )
                index = parentIndex
            else:
                break
        ## no cutting the list here: in a min heap only index 0 is guaranteed to be the
        ## smallest, so the last item is not the farthest point. convertToArr takes the
        ## maxHeapSize closest points instead.

    ## O(log(n)): take the smallest (index 0), move the last item to the top,
    ## then move it down while a child is smaller than it
    def remove(self, treeCopy):
        if len(treeCopy) == 0:
            return None
        firstVal = treeCopy[0]
        lastVal = treeCopy.pop()
        if len(treeCopy) == 0:
            return firstVal
        treeCopy[0] = lastVal
        index = 0
        while True:
            leftIndex = 2 * index + 1
            rightIndex = 2 * index + 2
            smallestIndex = index
            if (
                leftIndex < len(treeCopy)
                and treeCopy[leftIndex]["distance"]
                < treeCopy[smallestIndex]["distance"]
            ):
                smallestIndex = leftIndex
            if (
                rightIndex < len(treeCopy)
                and treeCopy[rightIndex]["distance"]
                < treeCopy[smallestIndex]["distance"]
            ):
                smallestIndex = rightIndex
            if smallestIndex == index:  ## both children are bigger (or missing): done
                break
            treeCopy[index], treeCopy[smallestIndex] = (
                treeCopy[smallestIndex],
                treeCopy[index],
            )
            index = smallestIndex
        return firstVal

    ## returns the maxHeapSize closest points as (distance, value), closest first
    def convertToArr(self):
        arr = []
        treeCopy = list(self.tree)  ## remove() only reorders the list, values are untouched
        for _ in range(min(self.maxHeapSize, len(treeCopy))):
            firstVal = self.remove(treeCopy)
            arr.append((firstVal["distance"], copy.deepcopy(firstVal["value"])))
        return arr
