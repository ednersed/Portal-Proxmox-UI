        // crFill: the {name} placeholders of a translated string, filled from vars
        const crFill = (s, vars) => Object.keys(vars).reduce((out, k) => out.split(`{${k}}`).join(vars[k]), s || '');
