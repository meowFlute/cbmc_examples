#ifndef X2C_UAV_MBD_HELPER_H
#define X2C_UAV_MBD_HELPER_H

/*
 * Proof-side access to the X2C-generated UAV controller (mbd/uav/generated).
 *
 * mbd_uav_init()/mbd_uav_step() drive the generated model exactly like
 * model/uav/controller_port_mbd.c, under names that do not collide with the
 * hand code's uav_ctrl_* functions.
 *
 * mbd_uav_state_t is the generated model's complete inter-step state, decoded
 * into plain values (see test/cbmc/include/uav_state_map.h for how it maps onto
 * the hand code):
 *   - the sources of the 20 LoopBreaker blocks (LoopBreakers run first in each
 *     X2C_Update, so their *inputs* carry the state from one step to the next);
 *   - the AutoSwitch Status pointers whose selector can be NaN (a NaN selector
 *     keeps the previous selection), decoded as "points at In1";
 *   - PILimit i_old / enable_old and TF1 in_old / Out.
 * Every other block field is either a constant parameter or overwritten before
 * it is read in each step.
 */

#include <stdbool.h>

#include "uav_ctrl_io.h"

typedef struct
{
    /* est: sensor low-pass filters (AutoSwitch Out feeding p_z .. Vg_z) */
    float est_p;
    float est_q;
    float est_r;
    float est_ps;
    float est_pd;
    float est_vg;
    /* est/one, est/ekf/one, est/gps/one (Out = 1.0f after the first step) and
     * every PILimit enable_old */
    bool started;
    /* est/ekf */
    float ekf_phi;   /* meas/phi (uSub) Out    */
    float ekf_theta; /* meas/theta (Saturation) Out */
    float ekf_p11;   /* meas/z/Sub21 Out       */
    float ekf_p12;   /* meas/z/Sub22 Out       */
    float ekf_p22;   /* meas/z/Sub23 Out       */
    bool ekf_accept_x; /* meas/x/K1, K2 Status == In1 */
    bool ekf_accept_y;
    bool ekf_accept_z;
    /* est/gps */
    float gps_pn;
    float gps_pe;
    float gps_chi;
    float gps_last_n;      /* gps_n_z_in (Gain 1.0) Out */
    float gps_last_e;
    float gps_last_course;
    bool gps_new_fix;      /* new_fix Status == In1 */
    /* mode switches, decoded from their AutoSwitch Status pointers */
    bool use_truth;   /* sel/* (11 switches on mode_est)                  */
    bool follow_path; /* guide/chi_err, h_c, phi_ff (on mode_guide)         */
    bool orbit;       /* guide/chi_err_path, h_path, phi_ff_path (path_type) */
    bool use_tecs;    /* lon/theta_c, delta_t (on mode_lon)                 */
    /* autopilot integrators (PILimit i_old) and yaw-damper washout (TF1) */
    float course_i;
    float altitude_i;
    float airspeed_i;
    float energy_i;
    float balance_i;
    float yaw_r_old;
    float yaw_out_old;
    /* The redundant encodings agree (always true for the hand code):
     * modes: the three "one" gains, five enable_old flags and every switch of
     *        the four mode groups;
     * ekf:   both switches of each accelerometer gate;
     * gps:   the new-fix switch points at In1 or In3. */
    bool modes_consistent;
    bool ekf_consistent;
    bool gps_consistent;
} mbd_uav_state_t;

void mbd_uav_init(void);
void mbd_uav_step(const uav_ctrl_in_t *in, uav_ctrl_out_t *out);

/* Overwrite the generated model's inter-step state (call after mbd_uav_init()). */
void mbd_uav_set_state(const mbd_uav_state_t *s);

/* Decode the generated model's inter-step state (including the consistency flags). */
void mbd_uav_get_state(mbd_uav_state_t *s);

/*
 * Compositional cuts (used with test/cbmc/stubs/uav_cut_*.c). Each one rewires
 * the generated model so that the blocks consuming a subsystem's outputs read
 * free values instead; the matching hand-code stub returns the same values,
 * or any NaN where the model's value is a NaN (mbd_uav_get_cut); the
 * subsystem then drops out of the proof on both sides. Call after
 * mbd_uav_init() and before the pre-state is set (the AutoSwitch Status
 * pointers must point at the rewired In3).
 *
 *   mbd_uav_cut_ekf:      gps/Cos5 and gps/Sin5 (the GPS smoother's roll input)
 *                         read cut->phi instead of ekf/meas/phi.
 *   mbd_uav_cut_estimate: the 11 truth/estimate selectors sel/* read the
 *                         estimate from *cut instead of the estimator. Nothing
 *                         else outside est/ reads an estimator signal.
 */
typedef struct
{
    float pn;
    float pe;
    float h;
    float va;
    float phi;
    float theta;
    float chi;
    float p;
    float q;
    float r;
    float vg;
} mbd_uav_estimate_t;

void mbd_uav_cut_ekf(const mbd_uav_estimate_t *cut);
void mbd_uav_cut_estimate(const mbd_uav_estimate_t *cut);

/*
 * The hand side of the last cut (for the hand-code stubs): each value is
 * fp-same to the model's (uav_fp_compare.h), so a NaN may have different bits
 * on the two sides. That is exactly what the proofs behind the cut establish.
 */
void mbd_uav_get_cut(mbd_uav_estimate_t *cut);

#endif /* X2C_UAV_MBD_HELPER_H */
