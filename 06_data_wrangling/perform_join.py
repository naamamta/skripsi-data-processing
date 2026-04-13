import polars as pl

def join_data(data_exim: pl.DataFrame, fixed_gravity: pl.DataFrame) -> pl.DataFrame:
    """
    Joins data_exim with fixed_gravity using Polars.
    
    Args:
        data_exim: The left (parent) DataFrame.
        fixed_gravity: The right DataFrame to be joined.
        
    Returns:
        data_final: The joined DataFrame.
    """
    
    # 1. Cast iso3_code to Int64 in fixed_gravity to match data_exim
    # fixed_gravity is the right-side table
    print("Casting iso3_code to Int64 in fixed_gravity...")
    fixed_gravity = fixed_gravity.with_columns(pl.col("iso3_code").cast(pl.Int64))

    # 2. Deduplicate fixed_gravity to ensure 1:1 mapping for the join keys
    # This prevents the 'row explosion' that causes duplicates after a left join
    # We keep the first occurrence for each (iso3_code, year) pair
    print("Deduplicating fixed_gravity on ['iso3_code', 'year']...")
    fixed_gravity_unique = fixed_gravity.unique(subset=["iso3_code", "year"], keep="first")

    # 3. Perform Left Join
    # data_exim is the left (parent) table
    print("Performing Left Join...")
    data_final = data_exim.join(
        fixed_gravity_unique,
        on=["iso3_code", "year"],
        how="left"
    )

    # Verification
    print(f"Rows in data_exim: {data_exim.height}")
    print(f"Rows in data_final: {data_final.height}")

    if data_final.height > data_exim.height:
        print("WARNING: Duplicates were introduced! The right table might not be unique on join keys.")
    else:
        print("Success: No duplicates introduced.")
    
    return data_final

# Instructions for use in Notebook:
# ---------------------------------
# Copy the function above or run this script if standalone.
# If using in the notebook where data_exim and fixed_gravity are already defined:
#
# data_final = join_data(data_exim, fixed_gravity)
# print(data_final.head())
