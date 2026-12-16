import copy


## Max heap stored in a list, capped at maxHeapSize items: the FARTHEST of the
## current closest points is always at index 0, so the KD tree search can check
## "is this new point closer than my worst result?" in O(1).
## For a node at index i:
##   parent      = (i - 1) // 2
##   left child  = 2 * i + 1
##   right child = 2 * i + 2
class MaxHeapTree:
    def __init__(self, maxHeapSize):
        self.maxHeapSize = maxHeapSize  ## k: how many closest points to keep
        self.tree = []

    def len(self):
        return len(self.tree)

    def isFull(self):
        return len(self.tree) >= self.maxHeapSize

    ## distance of the farthest point kept so far (top of the heap)
    def worstDistance(self):
        return self.tree[0]["distance"] if self.tree else None

    ## O(log(k)): keep the point only if it is one of the k closest seen so far
    def append(self, val, dist):
        if self.maxHeapSize <= 0:
            return
        if not self.isFull():
            ## room left: add to the end, then move it up while it is bigger than its parent
            self.tree.append({"distance": dist, "value": val})
            self.siftUp(len(self.tree) - 1)
        elif dist < self.tree[0]["distance"]:
            ## full: the new point beats the farthest one, so it takes the top spot
            self.tree[0] = {"distance": dist, "value": val}
            self.siftDown(self.tree, 0)

    def siftUp(self, index):
        while index > 0:
            parentIndex = (index - 1) // 2
            if self.tree[index]["distance"] > self.tree[parentIndex]["distance"]:
                self.tree[index], self.tree[parentIndex] = (
                    self.tree[parentIndex],
                    self.tree[index],
                )
                index = parentIndex
            else:
                break

    ## move the item at index down while a child is bigger than it
    def siftDown(self, tree, index):
        while True:
            leftIndex = 2 * index + 1
            rightIndex = 2 * index + 2
            largestIndex = index
            if (
                leftIndex < len(tree)
                and tree[leftIndex]["distance"] > tree[largestIndex]["distance"]
            ):
                largestIndex = leftIndex
            if (
                rightIndex < len(tree)
                and tree[rightIndex]["distance"] > tree[largestIndex]["distance"]
            ):
                largestIndex = rightIndex
            if largestIndex == index:  ## both children are smaller (or missing): done
                break
            tree[index], tree[largestIndex] = tree[largestIndex], tree[index]
            index = largestIndex

    ## O(log(k)): take the farthest (index 0), move the last item to the top, sift it down
    def remove(self, treeCopy):
        if len(treeCopy) == 0:
            return None
        firstVal = treeCopy[0]
        lastVal = treeCopy.pop()
        if len(treeCopy) > 0:
            treeCopy[0] = lastVal
            self.siftDown(treeCopy, 0)
        return firstVal

    ## returns the kept points as (distance, value), closest first:
    ## each remove gives the farthest one left, so fill the array from the last index to the first
    def convertToArr(self):
        treeCopy = list(self.tree)  ## remove() only reorders the list, values are untouched
        arr = [None] * len(treeCopy)
        for i in range(len(arr) - 1, -1, -1):
            farthest = self.remove(treeCopy)
            arr[i] = (farthest["distance"], copy.deepcopy(farthest["value"]))
        return arr
