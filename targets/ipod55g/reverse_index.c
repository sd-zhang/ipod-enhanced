/* iPod 25.1.3, only the BLHI in the reverse-index builder at 0xff2dc.
 * Keep Apple's index allocation, lifetime and (entry, original row) format.
 * The general 8-byte sort calls 0xb65b0 indirectly for every comparison. */
typedef unsigned int u32;
typedef struct { u32 entry, row; } Pair;
typedef struct { int lo, hi; } Range;
typedef void (*Sorter)(Pair *, u32, u32, u32);

static inline int after(Pair a, Pair b)
{
    /* b65b0 returns a wrapping difference, then the caller tests signed > 0. */
    return (int)(a.entry - b.entry) > 0;
}

static inline void swap(Pair *a, Pair *b)
{
    Pair tmp = *a;
    *a = *b;
    *b = tmp;
}

void ipod55g_pair_sort(Pair *v, u32 n, u32 compare, u32 context)
{
    if (n > 65535 || compare != 0xb65b0 || context != 0) {
        ((Sorter)0xaddd8)(v, n, compare, context);
        return;
    }
    if (n < 2) return;

    /* Consecutive slots often arrive in order. Only skip the sort when
     * every key is distinct and all differences fit in a signed word. */
    u32 first = v[0].entry, prev = first;
    u32 i = 1;
    for (; i < n; ++i) {
        u32 key = v[i].entry;
        if (key <= prev || key - first > 0x7fffffff) break;
        prev = key;
    }
    if (i == n) return;

    /* Mirror 0xaddd8's partition, ties and insertion cutoff exactly.
     * The smaller side has at most half as many rows, so 16 saved ranges
     * suffice even at 65535 rows. No recursion or heap allocation. */
    Range pending[16];
    int depth = 0, lo = 0, hi = (int)n - 1;
    for (;;) {
        while (hi - lo >= 16) {
            swap(&v[lo], &v[lo + (hi - lo) / 2]);
            int l = lo + 1, r = hi;
            for (;;) {
                while (l < r && after(v[lo], v[l])) ++l;
                while (r >= l && after(v[r], v[lo])) --r;
                if (l >= r) break;
                swap(&v[l], &v[r]);
                ++l;
                --r;
            }
            swap(&v[lo], &v[r]);
            if (r - lo <= hi - r) {
                pending[depth++] = (Range){r + 1, hi};
                hi = r - 1;
            } else {
                pending[depth++] = (Range){lo, r - 1};
                lo = r + 1;
            }
        }
        for (int pos = lo + 1; pos <= hi; ++pos) {
            Pair x = v[pos];
            int j = pos;
            while (j > lo && after(v[j-1], x)) {
                v[j] = v[j-1];
                --j;
            }
            v[j] = x;
        }
        if (!depth) return;
        Range next = pending[--depth];
        lo = next.lo;
        hi = next.hi;
    }
}
