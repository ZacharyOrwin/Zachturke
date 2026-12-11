#include "bot_connections.hpp"


namespace BotConnections {
	
	pros::Controller controller(pros::E_CONTROLLER_MASTER);

	pros::MotorGroup left_mg({-13,14,-15});
	pros::MotorGroup right_mg({18,-19,20});

	pros::Imu imu(1);
	pros::Rotation LRODOM(11);
	pros::Rotation FBODOM(12);

	pros::Motor JosephJaw(9);
	pros::MotorGroup LondonLift({2,-10});
	pros::adi::Pneumatics london_pneumatic('H', false);

	void initialize() {
		imu.reset(true);

		left_mg.set_brake_mode_all(pros::E_MOTOR_BRAKE_HOLD);
		right_mg.set_brake_mode_all(pros::E_MOTOR_BRAKE_HOLD);

		left_mg.set_gearing_all(pros::E_MOTOR_GEAR_BLUE);
		right_mg.set_gearing_all(pros::E_MOTOR_GEAR_BLUE);
		LondonLift.set_gearing_all(pros::E_MOTOR_GEAR_RED);//84:12
		JosephJaw.set_brake_mode(pros::E_MOTOR_BRAKE_HOLD);
	}
}
