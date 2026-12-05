"""Coding tasks for comparing coder models. Each test is appended to the model's code and run in the sandbox."""
TASKS=[
 ('peekable','''Write a class `Peekable` wrapping any iterable. It must support `iter()`/`next()`, `peek(default=<sentinel>)` which returns the next item without consuming it (raising StopIteration when exhausted and no default is given), `has_next()`, and `prepend(*items)` which pushes items back so they come out next, in the given order. Must work with infinite iterators and only pull from the source lazily.''',
 '''
import itertools
p=Peekable(itertools.count())
assert p.peek()==0 and next(p)==0 and p.peek()==1
p.prepend('a','b'); assert [next(p) for _ in range(4)]==['a','b',1,2]
q=Peekable([]); assert q.has_next() is False and q.peek(None) is None
try: q.peek(); raise SystemExit('peek should raise')
except StopIteration: pass
pulled=[]
def src():
    for i in range(3): pulled.append(i); yield i
r=Peekable(src()); assert pulled==[]; r.peek(); assert pulled==[0]
assert list(r)==[0,1,2] and not r.has_next()
r.prepend(9); assert r.has_next() and list(r)==[9]
'''),
 ('lru','''Write a class `LRUCache(capacity)` with `get(key, default=None)` and `put(key, value)`, both O(1), evicting the least recently used key when full. `get` of an existing key counts as a use. `len(cache)` returns the number of items. Capacity 0 stores nothing.''',
 '''
c=LRUCache(2); c.put(1,'a'); c.put(2,'b'); assert c.get(1)=='a'
c.put(3,'c'); assert c.get(2) is None and c.get(1)=='a' and c.get(3)=='c' and len(c)==2
c.put(1,'z'); c.put(4,'d'); assert c.get(3) is None and c.get(1)=='z'
z=LRUCache(0); z.put(1,1); assert z.get(1,'x')=='x' and len(z)==0
'''),
 ('intervals','''Write `merge_intervals(intervals)` taking a list of [start, end] pairs (ints, start<=end, unsorted) and returning a new sorted list of merged pairs as lists. Touching intervals like [1,2] and [2,3] merge. Do not mutate the input.''',
 '''
src=[[5,6],[1,3],[2,4],[6,8],[10,10]]
assert merge_intervals(src)==[[1,4],[5,8],[10,10]] and src[0]==[5,6]
assert merge_intervals([])==[] and merge_intervals([[1,1]])==[[1,1]]
assert merge_intervals([[1,10],[2,3],[4,5]])==[[1,10]]
'''),
 ('calc','''Write `evaluate(expr: str) -> float` for arithmetic with + - * / ^ (power, right-associative, binds tighter than unary minus so -2^2 == -4), parentheses, unary minus/plus, decimals and whitespace. Raise ValueError for malformed input (including empty input, unbalanced parens, trailing operators). Do not use eval/exec/compile.''',
 '''
assert evaluate('1 + 2*3')==7 and evaluate('(1+2)*3')==9 and evaluate('2^3^2')==512
assert evaluate('-2^2')==-4 and evaluate('--3')==3 and evaluate('2*-3')==-6
assert abs(evaluate('1.5/0.5 - .5')-2.5)<1e-9 and evaluate(' +4 ')==4
for bad in ['', '1+', '(1', '1)', '2**3', '1 2', 'abc']:
    try: evaluate(bad); raise SystemExit('accepted '+bad)
    except ValueError: pass
'''),
 ('dijkstra','''Write `shortest_path(graph, start, goal)` where graph is a dict node -> list of (neighbour, weight) with non-negative weights. Return (total_cost, [path nodes]) or (float('inf'), []) if unreachable. Nodes may appear only as neighbours. start == goal returns (0, [start]).''',
 '''
g={'a':[('b',1),('c',4)],'b':[('c',1),('d',5)],'c':[('d',1)]}
assert shortest_path(g,'a','d')==(3,['a','b','c','d'])
assert shortest_path(g,'d','a')==(float('inf'),[])
assert shortest_path(g,'a','a')==(0,['a']) and shortest_path({},'x','x')==(0,['x'])
assert shortest_path({'s':[('t',0)]},'s','t')==(0,['s','t'])
'''),
 ('toposort','''Write `topo_sort(deps)` where deps maps each item to a list of items it depends on (dependencies may not be keys themselves). Return a list where every item comes after its dependencies, breaking ties alphabetically so the result is deterministic. Raise ValueError naming a cycle if one exists.''',
 '''
assert topo_sort({'b':['a'],'c':['a','b'],'a':[]})==['a','b','c']
assert topo_sort({'z':[],'y':[],'x':['q']})==['q','x','y','z']
try: topo_sort({'a':['b'],'b':['a']}); raise SystemExit('missed cycle')
except ValueError: pass
try: topo_sort({'a':['a']}); raise SystemExit('missed self cycle')
except ValueError: pass
'''),
 ('bucket','''Write a class `TokenBucket(rate, capacity, clock=time.monotonic)` where rate is tokens per second. It starts full. `allow(n=1)` returns True and consumes n tokens if available, otherwise False and consumes nothing. Tokens refill continuously and never exceed capacity. Requests for more than capacity always return False.''',
 '''
t=[0.0]; b=TokenBucket(2,4,clock=lambda:t[0])
assert all(b.allow() for _ in range(4)) and not b.allow()
t[0]=0.49; assert not b.allow(); t[0]=0.5; assert b.allow() and not b.allow()
t[0]=100; assert b.allow(4) and not b.allow(); assert not b.allow(5)
t[0]=101; assert b.allow(2) and not b.allow(1)
'''),
 ('wrap','''Write `justify(text, width)` returning a list of lines fully justified to exactly `width` characters: words are separated by spaces with extra spaces distributed left-first; the last line and single-word lines are left-aligned and padded with spaces to width. Words longer than width get their own line unpadded and untruncated. Empty or whitespace-only text returns [].''',
 '''
assert justify('This is an example of text justification.',16)==['This    is    an','example  of text','justification.  ']
assert justify('a',3)==['a  '] and justify('   ',5)==[]
assert justify('hi supercalifragilistic yo',6)==['hi    ','supercalifragilistic','yo    ']
'''),
 ('roman','''Write `to_roman(n)` for 1..3999 and `from_roman(s)` that accepts only canonical uppercase numerals (e.g. reject 'IIII', 'IC', 'VX', 'MMMM', '', lowercase). Both raise ValueError on invalid input.''',
 '''
for n in range(1,4000): assert from_roman(to_roman(n))==n
assert to_roman(1994)=='MCMXCIV' and from_roman('MMXXIV')==2024
for bad in ['IIII','IC','VX','MMMM','','iv','XM','IIV']:
    try: from_roman(bad); raise SystemExit('accepted '+bad)
    except ValueError: pass
for bad in [0,4000,-1]:
    try: to_roman(bad); raise SystemExit('accepted '+str(bad))
    except ValueError: pass
'''),
 ('gather','''Write `async def gather_limited(factories, limit)` where factories is a list of zero-argument callables each returning a coroutine. Run them with at most `limit` running at once and return their results in input order. If any raises, cancel the ones still running/not started and re-raise that first exception.''',
 '''
import asyncio
running=[0]; peak=[0]
def job(i,d):
    async def go():
        running[0]+=1; peak[0]=max(peak[0],running[0])
        try: await asyncio.sleep(d); return i
        finally: running[0]-=1
    return go
assert asyncio.run(gather_limited([job(i,0.05*(5-i)) for i in range(6)],2))==list(range(6)) and peak[0]==2
started=[]
def boom():
    async def go(): await asyncio.sleep(0.01); raise KeyError('x')
    return go
def slow(i):
    async def go(): started.append(i); await asyncio.sleep(5); return i
    return go
async def main():
    try: await gather_limited([boom(),slow(1),slow(2),slow(3)],2); raise SystemExit('no raise')
    except KeyError: pass
import time; t=time.time(); asyncio.run(main()); assert time.time()-t<2 and started==[1]
'''),
 ('csv','''Write `parse_csv(text)` returning a list of rows (lists of strings) for RFC 4180 CSV: comma separated, fields optionally in double quotes, "" inside quotes is a literal quote, quoted fields may contain commas and newlines, rows end with \\n or \\r\\n, a trailing newline does not add a row. Raise ValueError for an unterminated quote. Do not use the csv module.''',
 '''
assert parse_csv('a,b\\r\\n"c,d","e""f"\\n')==[['a','b'],['c,d','e"f']]
assert parse_csv('"multi\\nline",x')==[['multi\\nline','x']]
assert parse_csv('a,,\\n')==[['a','','']] and parse_csv('')==[]
try: parse_csv('"open'); raise SystemExit('accepted')
except ValueError: pass
'''),
 ('fixbug','''This function should return the index of the first element >= target in a sorted list (len(xs) if none) but it has bugs. Return the corrected function, same name and signature.
```python
def lower_bound(xs, target):
    lo, hi = 0, len(xs) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if xs[mid] <= target:
            lo = mid
        else:
            hi = mid - 1
    return lo
```''',
 '''
import bisect,random
random.seed(1)
for _ in range(2000):
    xs=sorted(random.randint(0,20) for _ in range(random.randint(0,12))); t=random.randint(-2,22)
    assert lower_bound(xs,t)==bisect.bisect_left(xs,t),(xs,t)
'''),
]
