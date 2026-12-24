#include "x2c_uav_mbd_helper.h"

#include <stddef.h>

#include "TableStruct.h"
#include "X2C.h"
#include "uav_fp_compare.h"

volatile tTableStruct TheTableStruct;
volatile tTableStruct *TableStruct = &TheTableStruct;

#define M (x2cModel.blocks)

void mbd_uav_init(void)
{
    initTableStruct();
    X2C_Init();
}

void mbd_uav_step(const uav_ctrl_in_t *in, uav_ctrl_out_t *out)
{
    x2cModel.inports.bgyro_x = in->gyro_x;
    x2cModel.inports.bgyro_y = in->gyro_y;
    x2cModel.inports.bgyro_z = in->gyro_z;
    x2cModel.inports.baccel_x = in->accel_x;
    x2cModel.inports.baccel_y = in->accel_y;
    x2cModel.inports.baccel_z = in->accel_z;
    x2cModel.inports.bstatic_pres = in->static_pres;
    x2cModel.inports.bdiff_pres = in->diff_pres;
    x2cModel.inports.bgps_n = in->gps_n;
    x2cModel.inports.bgps_e = in->gps_e;
    x2cModel.inports.bgps_h = in->gps_h;
    x2cModel.inports.bgps_Vg = in->gps_Vg;
    x2cModel.inports.bgps_course = in->gps_course;
    x2cModel.inports.bmode_est = in->mode_est;
    x2cModel.inports.bmode_guide = in->mode_guide;
    x2cModel.inports.bmode_lon = in->mode_lon;
    x2cModel.inports.bcmd_Va = in->cmd_Va;
    x2cModel.inports.bcmd_h = in->cmd_h;
    x2cModel.inports.bcmd_chi = in->cmd_chi;
    x2cModel.inports.bpath_type = in->path_type;
    x2cModel.inports.bpath_r_n = in->path_r_n;
    x2cModel.inports.bpath_r_e = in->path_r_e;
    x2cModel.inports.bpath_r_d = in->path_r_d;
    x2cModel.inports.bpath_q_n = in->path_q_n;
    x2cModel.inports.bpath_q_e = in->path_q_e;
    x2cModel.inports.bpath_q_d = in->path_q_d;
    x2cModel.inports.bpath_c_n = in->path_c_n;
    x2cModel.inports.bpath_c_e = in->path_c_e;
    x2cModel.inports.bpath_c_d = in->path_c_d;
    x2cModel.inports.bpath_rho = in->path_rho;
    x2cModel.inports.bpath_lambda = in->path_lambda;
    x2cModel.inports.btrue_pn = in->true_pn;
    x2cModel.inports.btrue_pe = in->true_pe;
    x2cModel.inports.btrue_h = in->true_h;
    x2cModel.inports.btrue_Va = in->true_Va;
    x2cModel.inports.btrue_phi = in->true_phi;
    x2cModel.inports.btrue_theta = in->true_theta;
    x2cModel.inports.btrue_chi = in->true_chi;
    x2cModel.inports.btrue_p = in->true_p;
    x2cModel.inports.btrue_q = in->true_q;
    x2cModel.inports.btrue_r = in->true_r;
    x2cModel.inports.btrue_Vg = in->true_Vg;

    X2C_Update();

    out->delta_e = *x2cModel.outports.bo_delta_e;
    out->delta_a = *x2cModel.outports.bo_delta_a;
    out->delta_r = *x2cModel.outports.bo_delta_r;
    out->delta_t = *x2cModel.outports.bo_delta_t;
    out->est_pn = *x2cModel.outports.bo_est_pn;
    out->est_pe = *x2cModel.outports.bo_est_pe;
    out->est_h = *x2cModel.outports.bo_est_h;
    out->est_Va = *x2cModel.outports.bo_est_Va;
    out->est_phi = *x2cModel.outports.bo_est_phi;
    out->est_theta = *x2cModel.outports.bo_est_theta;
    out->est_chi = *x2cModel.outports.bo_est_chi;
    out->est_p = *x2cModel.outports.bo_est_p;
    out->est_q = *x2cModel.outports.bo_est_q;
    out->est_r = *x2cModel.outports.bo_est_r;
    out->est_Vg = *x2cModel.outports.bo_est_Vg;
    out->ref_h = *x2cModel.outports.bo_ref_h;
    out->ref_chi = *x2cModel.outports.bo_ref_chi;
    out->ref_phi = *x2cModel.outports.bo_ref_phi;
    out->ref_theta = *x2cModel.outports.bo_ref_theta;
}

/* ---- AutoSwitch groups that latch a mode (their selector can be NaN) ---- */

static AUTOSWITCH_FLOAT32 *const s_sel_switches[] = {
    &M.ssel.bVa, &M.ssel.bVg, &M.ssel.bchi, &M.ssel.bh,  &M.ssel.bp,    &M.ssel.bpe,
    &M.ssel.bphi, &M.ssel.bpn, &M.ssel.bq,  &M.ssel.br, &M.ssel.btheta};
static AUTOSWITCH_FLOAT32 *const s_guide_switches[] = {&M.sguide.bchi_err, &M.sguide.bh_c, &M.sguide.bphi_ff};
static AUTOSWITCH_FLOAT32 *const s_path_switches[] = {&M.sguide.bchi_err_path, &M.sguide.bh_path,
                                                      &M.sguide.bphi_ff_path};
static AUTOSWITCH_FLOAT32 *const s_lon_switches[] = {&M.slon.btheta_c, &M.slon.bdelta_t};
static AUTOSWITCH_FLOAT32 *const s_gate_x[] = {&M.sest.sekf.smeas.sx.bK1, &M.sest.sekf.smeas.sx.bK2};
static AUTOSWITCH_FLOAT32 *const s_gate_y[] = {&M.sest.sekf.smeas.sy.bK1, &M.sest.sekf.smeas.sy.bK2};
static AUTOSWITCH_FLOAT32 *const s_gate_z[] = {&M.sest.sekf.smeas.sz.bK1, &M.sest.sekf.smeas.sz.bK2};
static AUTOSWITCH_FLOAT32 *const s_new_fix[] = {&M.sest.sgps.bnew_fix};

#define COUNT(a) (sizeof(a) / sizeof((a)[0]))

/* Not static, so the proofs' --unwindset can name their loops. */
void mbd_uav_set_switch_group(AUTOSWITCH_FLOAT32 *const *sw, size_t n, bool sel_in1);
bool mbd_uav_switch_group_get(AUTOSWITCH_FLOAT32 *const *sw);
bool mbd_uav_switch_group_consistent(AUTOSWITCH_FLOAT32 *const *sw, size_t n);

void mbd_uav_set_switch_group(AUTOSWITCH_FLOAT32 *const *sw, size_t n, bool sel_in1)
{
    for (size_t i = 0; i < n; i++)
    {
        sw[i]->Status = sel_in1 ? sw[i]->In1 : sw[i]->In3;
    }
}

bool mbd_uav_switch_group_get(AUTOSWITCH_FLOAT32 *const *sw)
{
    return sw[0]->Status == sw[0]->In1;
}

bool mbd_uav_switch_group_consistent(AUTOSWITCH_FLOAT32 *const *sw, size_t n)
{
    const bool first = mbd_uav_switch_group_get(sw);
    bool ok = true;
    for (size_t i = 0; i < n; i++)
    {
        ok = ok && (sw[i]->Status == sw[i]->In1 || sw[i]->Status == sw[i]->In3) &&
             ((sw[i]->Status == sw[i]->In1) == first);
    }
    return ok;
}

static bool started_consistent(void)
{
    const bool started = (M.sest.bone.Out == 1.0f);

    return (started || (M.sest.bone.Out == 0.0f)) && (M.sest.sekf.bone.Out == M.sest.bone.Out) &&
           (M.sest.sgps.bone.Out == M.sest.bone.Out) && (M.slat.bcourse_pi.enable_old == started) &&
           (M.slon.balt_pi.enable_old == started) && (M.slon.bVa_pi.enable_old == started) &&
           (M.slon.bE_pi.enable_old == started) && (M.slon.bB_pi.enable_old == started);
}

void mbd_uav_set_state(const mbd_uav_state_t *s)
{
    const float one = s->started ? 1.0f : 0.0f;

    M.sest.bp.Out = s->est_p;
    M.sest.bq.Out = s->est_q;
    M.sest.br.Out = s->est_r;
    M.sest.bps.Out = s->est_ps;
    M.sest.bpd.Out = s->est_pd;
    M.sest.bVg.Out = s->est_vg;

    M.sest.bone.Out = one;
    M.sest.sekf.bone.Out = one;
    M.sest.sgps.bone.Out = one;
    M.slat.bcourse_pi.enable_old = s->started;
    M.slon.balt_pi.enable_old = s->started;
    M.slon.bVa_pi.enable_old = s->started;
    M.slon.bE_pi.enable_old = s->started;
    M.slon.bB_pi.enable_old = s->started;

    M.sest.sekf.smeas.bphi.Out = s->ekf_phi;
    M.sest.sekf.smeas.btheta.Out = s->ekf_theta;
    M.sest.sekf.smeas.sz.bSub21.Out = s->ekf_p11;
    M.sest.sekf.smeas.sz.bSub22.Out = s->ekf_p12;
    M.sest.sekf.smeas.sz.bSub23.Out = s->ekf_p22;
    mbd_uav_set_switch_group(s_gate_x, COUNT(s_gate_x), s->ekf_accept_x);
    mbd_uav_set_switch_group(s_gate_y, COUNT(s_gate_y), s->ekf_accept_y);
    mbd_uav_set_switch_group(s_gate_z, COUNT(s_gate_z), s->ekf_accept_z);

    M.sest.sgps.bpn.Out = s->gps_pn;
    M.sest.sgps.bpe.Out = s->gps_pe;
    M.sest.sgps.bchi.Out = s->gps_chi;
    M.sest.sgps.bgps_n_z_in.Out = s->gps_last_n;
    M.sest.sgps.bgps_e_z_in.Out = s->gps_last_e;
    M.sest.sgps.bgps_chi_z_in.Out = s->gps_last_course;
    mbd_uav_set_switch_group(s_new_fix, COUNT(s_new_fix), s->gps_new_fix);

    mbd_uav_set_switch_group(s_sel_switches, COUNT(s_sel_switches), s->use_truth);
    mbd_uav_set_switch_group(s_guide_switches, COUNT(s_guide_switches), s->follow_path);
    mbd_uav_set_switch_group(s_path_switches, COUNT(s_path_switches), s->orbit);
    mbd_uav_set_switch_group(s_lon_switches, COUNT(s_lon_switches), s->use_tecs);

    M.slat.bcourse_pi.i_old = s->course_i;
    M.slon.balt_pi.i_old = s->altitude_i;
    M.slon.bVa_pi.i_old = s->airspeed_i;
    M.slon.bE_pi.i_old = s->energy_i;
    M.slon.bB_pi.i_old = s->balance_i;
    M.slat.bwashout.in_old = s->yaw_r_old;
    M.slat.bwashout.Out = s->yaw_out_old;
}

void mbd_uav_get_state(mbd_uav_state_t *s)
{
    s->est_p = M.sest.bp.Out;
    s->est_q = M.sest.bq.Out;
    s->est_r = M.sest.br.Out;
    s->est_ps = M.sest.bps.Out;
    s->est_pd = M.sest.bpd.Out;
    s->est_vg = M.sest.bVg.Out;

    /* the three "one" gains and the five enable_old flags must agree */
    s->started = (M.sest.bone.Out == 1.0f) && (M.sest.sekf.bone.Out == 1.0f) && (M.sest.sgps.bone.Out == 1.0f) &&
                 M.slat.bcourse_pi.enable_old && M.slon.balt_pi.enable_old && M.slon.bVa_pi.enable_old &&
                 M.slon.bE_pi.enable_old && M.slon.bB_pi.enable_old;

    s->ekf_phi = M.sest.sekf.smeas.bphi.Out;
    s->ekf_theta = M.sest.sekf.smeas.btheta.Out;
    s->ekf_p11 = M.sest.sekf.smeas.sz.bSub21.Out;
    s->ekf_p12 = M.sest.sekf.smeas.sz.bSub22.Out;
    s->ekf_p22 = M.sest.sekf.smeas.sz.bSub23.Out;
    s->ekf_accept_x = mbd_uav_switch_group_get(s_gate_x);
    s->ekf_accept_y = mbd_uav_switch_group_get(s_gate_y);
    s->ekf_accept_z = mbd_uav_switch_group_get(s_gate_z);

    s->gps_pn = M.sest.sgps.bpn.Out;
    s->gps_pe = M.sest.sgps.bpe.Out;
    s->gps_chi = M.sest.sgps.bchi.Out;
    s->gps_last_n = M.sest.sgps.bgps_n_z_in.Out;
    s->gps_last_e = M.sest.sgps.bgps_e_z_in.Out;
    s->gps_last_course = M.sest.sgps.bgps_chi_z_in.Out;
    s->gps_new_fix = mbd_uav_switch_group_get(s_new_fix);

    s->use_truth = mbd_uav_switch_group_get(s_sel_switches);
    s->follow_path = mbd_uav_switch_group_get(s_guide_switches);
    s->orbit = mbd_uav_switch_group_get(s_path_switches);
    s->use_tecs = mbd_uav_switch_group_get(s_lon_switches);

    s->course_i = M.slat.bcourse_pi.i_old;
    s->altitude_i = M.slon.balt_pi.i_old;
    s->airspeed_i = M.slon.bVa_pi.i_old;
    s->energy_i = M.slon.bE_pi.i_old;
    s->balance_i = M.slon.bB_pi.i_old;
    s->yaw_r_old = M.slat.bwashout.in_old;
    s->yaw_out_old = M.slat.bwashout.Out;

    s->modes_consistent = started_consistent() &&
                          mbd_uav_switch_group_consistent(s_sel_switches, COUNT(s_sel_switches)) &&
                          mbd_uav_switch_group_consistent(s_guide_switches, COUNT(s_guide_switches)) &&
                          mbd_uav_switch_group_consistent(s_path_switches, COUNT(s_path_switches)) &&
                          mbd_uav_switch_group_consistent(s_lon_switches, COUNT(s_lon_switches));
    s->ekf_consistent = mbd_uav_switch_group_consistent(s_gate_x, COUNT(s_gate_x)) &&
                        mbd_uav_switch_group_consistent(s_gate_y, COUNT(s_gate_y)) &&
                        mbd_uav_switch_group_consistent(s_gate_z, COUNT(s_gate_z));
    s->gps_consistent = mbd_uav_switch_group_consistent(s_new_fix, COUNT(s_new_fix));
}

static mbd_uav_estimate_t s_cut;

void mbd_uav_cut_ekf(const mbd_uav_estimate_t *cut)
{
    s_cut = *cut;
    M.sest.sgps.bCos5.In = &s_cut.phi;
    M.sest.sgps.bSin5.In = &s_cut.phi;
}

void mbd_uav_cut_estimate(const mbd_uav_estimate_t *cut)
{
    s_cut = *cut;
    M.ssel.bpn.In3 = &s_cut.pn;
    M.ssel.bpe.In3 = &s_cut.pe;
    M.ssel.bh.In3 = &s_cut.h;
    M.ssel.bVa.In3 = &s_cut.va;
    M.ssel.bphi.In3 = &s_cut.phi;
    M.ssel.btheta.In3 = &s_cut.theta;
    M.ssel.bchi.In3 = &s_cut.chi;
    M.ssel.bp.In3 = &s_cut.p;
    M.ssel.bq.In3 = &s_cut.q;
    M.ssel.br.In3 = &s_cut.r;
    M.ssel.bVg.In3 = &s_cut.vg;
}

void mbd_uav_get_cut(mbd_uav_estimate_t *cut)
{
    cut->pn = uav_any_fp_same(s_cut.pn);
    cut->pe = uav_any_fp_same(s_cut.pe);
    cut->h = uav_any_fp_same(s_cut.h);
    cut->va = uav_any_fp_same(s_cut.va);
    cut->phi = uav_any_fp_same(s_cut.phi);
    cut->theta = uav_any_fp_same(s_cut.theta);
    cut->chi = uav_any_fp_same(s_cut.chi);
    cut->p = uav_any_fp_same(s_cut.p);
    cut->q = uav_any_fp_same(s_cut.q);
    cut->r = uav_any_fp_same(s_cut.r);
    cut->vg = uav_any_fp_same(s_cut.vg);
}
