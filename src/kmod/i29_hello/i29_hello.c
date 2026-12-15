// SPDX-License-Identifier: GPL-2.0
/* i29_hello: minimal proof that our own code runs in the stock i29 kernel. */
#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/init.h>

static int __init i29_hello_init(void)
{
	printk(KERN_INFO "i29_hello: loaded, our code runs in kernel 4.9.206\n");
	return 0;
}

static void __exit i29_hello_exit(void)
{
	printk(KERN_INFO "i29_hello: unloaded\n");
}

module_init(i29_hello_init);
module_exit(i29_hello_exit);
MODULE_LICENSE("GPL");
