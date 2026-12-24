#ifndef UAV_STATE_MAP_H
#define UAV_STATE_MAP_H

/*
 * Coupling invariant between hand-code/uav (all state in uav_ctrl.c's
 * `static uav_ctrl_t s_ctrl`) and the X2C-generated model's inter-step state
 * (decoded by x2c_uav_mbd_helper.c into mbd_uav_state_t).
 *
 * Included AFTER `#include "uav_ctrl.c"` so the hand code keeps internal
 * linkage in production builds.
 *
 * Equality contract (doc/uav/controller_interface.md, sec. 6): two float values
 * agree when they have identical bits, or when both are NaN (NaN payloads are
 * not part of the contract; hardware and CBMC treat them differently).
 *
 * Every register is coupled bit-exactly except the five where the hand code
 * leaves out an identity operation the model performs (x * 1.0f, x - 0.0f), so
 * a NaN may come out with a different payload:
 *   gps_last_n / gps_last_e / gps_last_course  (model stores gps * 1.0f)
 *   ekf_phi, gps_chi                           (model wraps x - 0.0f, the
 *                                               hand code wraps x)
 * Those are coupled with uav_fp_same(). The others use UAV_REG_SAME(), which
 * is bit-exact unless the proofs are built with -DUAV_NAN_TOLERANT (see
 * uav_fp_compare.h).
 */

#include <stdbool.h>

#include "uav_fp_compare.h"
#include "x2c_uav_mbd_helper.h"

/* ---- hand-code state ------------------------------------------------------ */

/* Arbitrary hand-code state: every register any value, every flag any value. */
static inline void hand_uav_set_nondet_state(void)
{
    s_ctrl.started = nondet_bool();
    s_ctrl.use_truth = nondet_bool();
    s_ctrl.follow_path = nondet_bool();
    s_ctrl.orbit = nondet_bool();
    s_ctrl.use_tecs = nondet_bool();

    s_ctrl.est.p = nondet_float();
    s_ctrl.est.q = nondet_float();
    s_ctrl.est.r = nondet_float();
    s_ctrl.est.static_pres = nondet_float();
    s_ctrl.est.diff_pres = nondet_float();
    s_ctrl.est.vg = nondet_float();

    s_ctrl.est.ekf.phi = nondet_float();
    s_ctrl.est.ekf.theta = nondet_float();
    s_ctrl.est.ekf.p11 = nondet_float();
    s_ctrl.est.ekf.p12 = nondet_float();
    s_ctrl.est.ekf.p22 = nondet_float();
    s_ctrl.est.ekf.accept_x = nondet_bool();
    s_ctrl.est.ekf.accept_y = nondet_bool();
    s_ctrl.est.ekf.accept_z = nondet_bool();

    s_ctrl.est.gps.pn = nondet_float();
    s_ctrl.est.gps.pe = nondet_float();
    s_ctrl.est.gps.chi = nondet_float();
    s_ctrl.est.gps.last_n = nondet_float();
    s_ctrl.est.gps.last_e = nondet_float();
    s_ctrl.est.gps.last_course = nondet_float();
    s_ctrl.est.gps.new_fix = nondet_bool();

    s_ctrl.ap.course_i = nondet_float();
    s_ctrl.ap.altitude_i = nondet_float();
    s_ctrl.ap.airspeed_i = nondet_float();
    s_ctrl.ap.energy_i = nondet_float();
    s_ctrl.ap.balance_i = nondet_float();
    s_ctrl.ap.yaw_r_old = nondet_float();
    s_ctrl.ap.yaw_out_old = nondet_float();
}

/* The hand-code state in the model's terms (the abstraction function). */
static inline void hand_uav_get_state(mbd_uav_state_t *s)
{
    s->est_p = s_ctrl.est.p;
    s->est_q = s_ctrl.est.q;
    s->est_r = s_ctrl.est.r;
    s->est_ps = s_ctrl.est.static_pres;
    s->est_pd = s_ctrl.est.diff_pres;
    s->est_vg = s_ctrl.est.vg;
    s->started = s_ctrl.started;

    s->ekf_phi = s_ctrl.est.ekf.phi;
    s->ekf_theta = s_ctrl.est.ekf.theta;
    s->ekf_p11 = s_ctrl.est.ekf.p11;
    s->ekf_p12 = s_ctrl.est.ekf.p12;
    s->ekf_p22 = s_ctrl.est.ekf.p22;
    s->ekf_accept_x = s_ctrl.est.ekf.accept_x;
    s->ekf_accept_y = s_ctrl.est.ekf.accept_y;
    s->ekf_accept_z = s_ctrl.est.ekf.accept_z;

    s->gps_pn = s_ctrl.est.gps.pn;
    s->gps_pe = s_ctrl.est.gps.pe;
    s->gps_chi = s_ctrl.est.gps.chi;
    s->gps_last_n = s_ctrl.est.gps.last_n;
    s->gps_last_e = s_ctrl.est.gps.last_e;
    s->gps_last_course = s_ctrl.est.gps.last_course;
    s->gps_new_fix = s_ctrl.est.gps.new_fix;

    s->use_truth = s_ctrl.use_truth;
    s->follow_path = s_ctrl.follow_path;
    s->orbit = s_ctrl.orbit;
    s->use_tecs = s_ctrl.use_tecs;

    s->course_i = s_ctrl.ap.course_i;
    s->altitude_i = s_ctrl.ap.altitude_i;
    s->airspeed_i = s_ctrl.ap.airspeed_i;
    s->energy_i = s_ctrl.ap.energy_i;
    s->balance_i = s_ctrl.ap.balance_i;
    s->yaw_r_old = s_ctrl.ap.yaw_r_old;
    s->yaw_out_old = s_ctrl.ap.yaw_out_old;

    s->modes_consistent = true;
    s->ekf_consistent = true;
    s->gps_consistent = true;
}

/*
 * Put the model into an arbitrary state coupled to the current hand state:
 * the same values, except that the NaN-tolerant registers may hold any NaN
 * where the hand code holds a NaN. Shares the hand state's values (no fresh
 * variables) everywhere else. With -DUAV_NAN_TOLERANT every float register is
 * NaN-tolerant.
 */
static inline void mbd_uav_set_coupled_state(void)
{
    mbd_uav_state_t s;

    hand_uav_get_state(&s);
    s.ekf_phi = uav_any_fp_same(s.ekf_phi);
    s.gps_chi = uav_any_fp_same(s.gps_chi);
    s.gps_last_n = uav_any_fp_same(s.gps_last_n);
    s.gps_last_e = uav_any_fp_same(s.gps_last_e);
    s.gps_last_course = uav_any_fp_same(s.gps_last_course);
#ifdef UAV_NAN_TOLERANT
    s.est_p = UAV_REG_COUPLE(s.est_p);
    s.est_q = UAV_REG_COUPLE(s.est_q);
    s.est_r = UAV_REG_COUPLE(s.est_r);
    s.est_ps = UAV_REG_COUPLE(s.est_ps);
    s.est_pd = UAV_REG_COUPLE(s.est_pd);
    s.est_vg = UAV_REG_COUPLE(s.est_vg);
    s.ekf_theta = UAV_REG_COUPLE(s.ekf_theta);
    s.ekf_p11 = UAV_REG_COUPLE(s.ekf_p11);
    s.ekf_p12 = UAV_REG_COUPLE(s.ekf_p12);
    s.ekf_p22 = UAV_REG_COUPLE(s.ekf_p22);
    s.gps_pn = UAV_REG_COUPLE(s.gps_pn);
    s.gps_pe = UAV_REG_COUPLE(s.gps_pe);
    s.course_i = UAV_REG_COUPLE(s.course_i);
    s.altitude_i = UAV_REG_COUPLE(s.altitude_i);
    s.airspeed_i = UAV_REG_COUPLE(s.airspeed_i);
    s.energy_i = UAV_REG_COUPLE(s.energy_i);
    s.balance_i = UAV_REG_COUPLE(s.balance_i);
    s.yaw_r_old = UAV_REG_COUPLE(s.yaw_r_old);
    s.yaw_out_old = UAV_REG_COUPLE(s.yaw_out_old);
#endif
    mbd_uav_set_state(&s);
}

/* ---- coupling, split by subsystem (the conjunction is the full invariant) ---- */

static inline bool uav_modes_coupled(const mbd_uav_state_t *m, const mbd_uav_state_t *h)
{
    return m->modes_consistent && (m->started == h->started) && (m->use_truth == h->use_truth) &&
           (m->follow_path == h->follow_path) && (m->orbit == h->orbit) && (m->use_tecs == h->use_tecs);
}

static inline bool uav_filters_coupled(const mbd_uav_state_t *m, const mbd_uav_state_t *h)
{
    return UAV_REG_SAME(m->est_p, h->est_p) && UAV_REG_SAME(m->est_q, h->est_q) &&
           UAV_REG_SAME(m->est_r, h->est_r) && UAV_REG_SAME(m->est_ps, h->est_ps) &&
           UAV_REG_SAME(m->est_pd, h->est_pd) && UAV_REG_SAME(m->est_vg, h->est_vg);
}

static inline bool uav_ekf_coupled(const mbd_uav_state_t *m, const mbd_uav_state_t *h)
{
    return m->ekf_consistent && uav_fp_same(m->ekf_phi, h->ekf_phi) && UAV_REG_SAME(m->ekf_theta, h->ekf_theta) &&
           UAV_REG_SAME(m->ekf_p11, h->ekf_p11) && UAV_REG_SAME(m->ekf_p12, h->ekf_p12) &&
           UAV_REG_SAME(m->ekf_p22, h->ekf_p22) && (m->ekf_accept_x == h->ekf_accept_x) &&
           (m->ekf_accept_y == h->ekf_accept_y) && (m->ekf_accept_z == h->ekf_accept_z);
}

static inline bool uav_gps_coupled(const mbd_uav_state_t *m, const mbd_uav_state_t *h)
{
    return m->gps_consistent && UAV_REG_SAME(m->gps_pn, h->gps_pn) && UAV_REG_SAME(m->gps_pe, h->gps_pe) &&
           uav_fp_same(m->gps_chi, h->gps_chi) && uav_fp_same(m->gps_last_n, h->gps_last_n) &&
           uav_fp_same(m->gps_last_e, h->gps_last_e) && uav_fp_same(m->gps_last_course, h->gps_last_course) &&
           (m->gps_new_fix == h->gps_new_fix);
}

static inline bool uav_rudder_coupled(const mbd_uav_state_t *m, const mbd_uav_state_t *h)
{
    return UAV_REG_SAME(m->yaw_r_old, h->yaw_r_old) && UAV_REG_SAME(m->yaw_out_old, h->yaw_out_old);
}

static inline bool uav_lateral_coupled(const mbd_uav_state_t *m, const mbd_uav_state_t *h)
{
    return UAV_REG_SAME(m->course_i, h->course_i);
}

static inline bool uav_longitudinal_coupled(const mbd_uav_state_t *m, const mbd_uav_state_t *h)
{
    return UAV_REG_SAME(m->altitude_i, h->altitude_i) && UAV_REG_SAME(m->airspeed_i, h->airspeed_i) &&
           UAV_REG_SAME(m->energy_i, h->energy_i) && UAV_REG_SAME(m->balance_i, h->balance_i);
}

static inline bool uav_all_coupled(const mbd_uav_state_t *m, const mbd_uav_state_t *h)
{
    return uav_modes_coupled(m, h) && uav_filters_coupled(m, h) && uav_ekf_coupled(m, h) && uav_gps_coupled(m, h) &&
           uav_rudder_coupled(m, h) && uav_lateral_coupled(m, h) && uav_longitudinal_coupled(m, h);
}

#endif /* UAV_STATE_MAP_H */
