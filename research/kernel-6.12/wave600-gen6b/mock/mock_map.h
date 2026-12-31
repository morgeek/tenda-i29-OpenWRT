/* wave600_dma.c gives its memory to the chip through this: fail_map says which time it does not work */
#include <linux/dma-mapping.h>
bool mock_map_fails(void);
#undef dma_map_single
#define dma_map_single(d, a, s, r) (mock_map_fails() ? DMA_MAPPING_ERROR : dma_map_single_attrs(d, a, s, r, 0))
