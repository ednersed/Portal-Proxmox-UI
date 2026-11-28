


        // one lm-sensors row (get_node_sensors): the state comes from its own Max and Critical and
        // the chip's alarm flag. alarm is false wherever the chip has no alarm file, so false alone
        // never makes a row normal: that takes a limit the value is below. The answer has no lower
        // limit, so only a temperature can be normal below the top; a fan or a rail below Max is
        // said as just that (a stopped fan or a dead rail is below Max too)
        const CR_NH_TEMP_FLOOR = -40;   // a reading below this is a sensor error code (-127, -128, -273), not a temperature
