/* Native 4G album row numbers are one-based. Zero selects All and
 * must never be returned for an invalid Recently Added selection. */
#define RECENT_LIST 0x6252
#define RECENT_LIMIT 60
struct recent_album { unsigned date, row, id; };
struct recent_index {
    unsigned count, total;
    struct recent_album album[RECENT_LIMIT];
};
int recent_build(unsigned char *q, struct recent_index *index);
