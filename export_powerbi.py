"""
Command-Line Runner for Power BI Data Export.
Generates all normalized CSV datasets in the `power_bi_data/` directory.
"""
from app import create_app
from app.powerbi_exporter import export_all_powerbi_datasets

if __name__ == '__main__':
    app = create_app()
    with app.app_context():
        print("Exporting datasets for Power BI...")
        results, output_dir = export_all_powerbi_datasets()
        print(f"Power BI datasets exported successfully to: {output_dir}")
        for filename, row_count in results.items():
            print(f"  - {filename:<28} : {row_count:>4} records")
        print("\nAll datasets are clean, normalized, and ready for Power BI Desktop import.")

