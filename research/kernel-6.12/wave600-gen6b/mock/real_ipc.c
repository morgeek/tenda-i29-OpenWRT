// SPDX-License-Identifier: GPL-2.0
/*
 * The message queue of the driver, wave600_ipc.c as it is, for cmd_late() of wave600_mock.c. The rest of the simulated chip
 * answers in its own fw_wait_answer(): the names that both have get another one here.
 */
#define wave600_ipc_cmd			real_ipc_cmd
#define wave600_ipc_cmd_radio		real_ipc_cmd_radio
#define wave600_ipc_cmd_raw		real_ipc_cmd_raw
#define wave600_ipc_cmd_vap		real_ipc_cmd_vap
#define wave600_ipc_init		real_ipc_init
#define wave600_ipc_cleanup		real_ipc_cleanup
#define wave600_ipc_isr			real_ipc_isr
#define wave600_ipc_service_control	real_ipc_service_control
#define wave600_ipc_dbg_cmd		real_ipc_dbg_cmd
#define wave600_ipc_dbg_set_severity	real_ipc_dbg_set_severity
#define wave600_ipc_fw_logger_init	real_ipc_fw_logger_init
#define wave600_ipc_fw_logger_cleanup	real_ipc_fw_logger_cleanup
#define wave600_ipc_diag_fw_state	real_ipc_diag_fw_state
#include "wave600_ipc.c"

/* As in wave600_mock.c */
int real_ipc_request(struct wave600_dev *w, u16 id, void *cfm, size_t len, unsigned long ms);
void real_ipc_read(struct wave600_dev *w);

int real_ipc_request(struct wave600_dev *w, u16 id, void *cfm, size_t len, unsigned long ms)
{
	return __wave600_ipc_cmd_radio(w, 0, id, id, NULL, 0, cfm, len, ms, 0);
}

void real_ipc_read(struct wave600_dev *w)
{
	wave600_ipc_process_fifo_ind(w);
}
