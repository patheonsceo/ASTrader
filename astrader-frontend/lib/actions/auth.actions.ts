'use server';

import { createClient } from "@/lib/supabase/server";
import { inngest } from "@/lib/inngest/client";
import { redirect } from "next/navigation";

export const signUpWithEmail = async ({ email, password, fullName, country, investmentGoals, riskTolerance, preferredIndustry }: SignUpFormData) => {
    try {
        const supabase = await createClient();

        // Sign up the user
        const { data, error } = await supabase.auth.signUp({
            email,
            password,
            options: {
                data: {
                    full_name: fullName,
                    country,
                    investment_goals: investmentGoals,
                    risk_tolerance: riskTolerance,
                    preferred_industry: preferredIndustry,
                },
            },
        });

        if (error) {
            console.error('Sign up failed:', error);
            return { success: false, error: error.message };
        }

        // Trigger Inngest event for user creation
        if (data.user) {
            await inngest.send({
                name: 'app/user.created',
                data: {
                    email,
                    name: fullName,
                    country,
                    investmentGoals,
                    riskTolerance,
                    preferredIndustry
                }
            });
        }

        return { success: true, data };
    } catch (e) {
        console.error('Sign up failed:', e);
        const errorMessage = e instanceof Error ? e.message : 'An unexpected error occurred during sign up';
        return { success: false, error: errorMessage };
    }
}

export const signInWithEmail = async ({ email, password }: SignInFormData) => {
    try {
        const supabase = await createClient();

        const { data, error } = await supabase.auth.signInWithPassword({
            email,
            password,
        });

        if (error) {
            console.error('Sign in failed:', error);
            return { success: false, error: error.message };
        }

        return { success: true, data };
    } catch (e) {
        console.error('Sign in failed', e);
        const errorMessage = e instanceof Error ? e.message : 'Sign in failed';
        return { success: false, error: errorMessage };
    }
}

export const signOut = async () => {
    try {
        const supabase = await createClient();
        await supabase.auth.signOut();
        redirect('/sign-in');
    } catch (e) {
        console.error('Sign out failed', e);
        return { success: false, error: 'Sign out failed' };
    }
}

export const getUser = async () => {
    try {
        const supabase = await createClient();
        const { data: { user }, error } = await supabase.auth.getUser();

        if (error) {
            return { success: false, error: error.message };
        }

        return { success: true, data: user };
    } catch (e) {
        console.error('Get user failed', e);
        return { success: false, error: 'Failed to get user' };
    }
}
