#include "pointers_structs.h"

size_t wagon_count_limited(const struct wagon *head, size_t limit)
{
    size_t count = 0u;

    while ((head != NULL) && (count < limit)) {
        count++;
        head = head->next;
    }

    return count;
}

struct wagon *wagon_find_limited(struct wagon *head, uint32_t seq,
                                 size_t limit)
{
    size_t steps = 0u;

    while ((head != NULL) && (steps < limit)) {
        if (head->seq == seq) {
            return head;
        }
        steps++;
        head = head->next;
    }

    return NULL;
}
