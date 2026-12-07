/* host.h - the unit test's stand-ins for stacked.c built with -DHOST (test_stacked.c; test_stacked.py writes the host
 * fw.h, whose FW_* variables point into h_mem).  post() records the request instead of posting it to the DbCli task. */
extern unsigned char h_mem[];
struct h_post { u32 player, key0, id; void *f1, *f2; };
extern struct h_post h_posts[64];
extern int h_nposts, h_post_ok;

static int post(u32 player, u32 key0, u32 id, void *f1, void *f2)
{
    if (!h_post_ok)
        return 0;
    if (h_nposts < 64) {
        h_posts[h_nposts].player = player; h_posts[h_nposts].key0 = key0; h_posts[h_nposts].id = id;
        h_posts[h_nposts].f1 = f1; h_posts[h_nposts].f2 = f2;
    }
    h_nposts++;
    return 1;
}
