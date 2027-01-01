/* wave600_dma.c gives its memory to the chip through this: fail_map says which time it does not work */
#include <linux/dma-mapping.h>
bool mock_map_fails(void);
#undef dma_map_single
#define dma_map_single(d, a, s, r) (mock_map_fails() ? DMA_MAPPING_ERROR : dma_map_single_attrs(d, a, s, r, 0))
/* and gives its rings back through this */
void mock_ring_back(void);
#define dma_free_coherent(d, s, c, h) do { mock_ring_back(); dma_free_attrs(d, s, c, h, 0); } while (0)

/* The counters of the rings are registers of the chip, not memory: wave600_mock.c */
void mock_ring_writel(unsigned int v, volatile void __iomem *reg);
#undef __raw_writel
#define __raw_writel mock_ring_writel
